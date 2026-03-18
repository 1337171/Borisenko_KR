from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from flask import Flask, jsonify, render_template, request

from cypher import DEFAULT_SID, encrypt, decrypt


APP_HOST = "127.0.0.1"
APP_PORT = 5000

SID = DEFAULT_SID  # 70200859
DATA_FILE = Path(__file__).resolve().parent / "messages.csv"
LOG_FILE = Path(__file__).resolve().parent / "server.log"


app = Flask(__name__)


def log_event(text: str) -> None:
    """Простое логирование запросов в файл server.log."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} | {text}\n"
    try:
        LOG_FILE.write_text(LOG_FILE.read_text(encoding="utf-8") + line, encoding="utf-8")
    except Exception:
        # Если лог недоступен — не мешаем работе сервера
        pass


def ensure_csv_exists() -> None:
    if not DATA_FILE.exists():
        DATA_FILE.write_text("", encoding="utf-8")


def next_message_id() -> int:
    ensure_csv_exists()
    rows = DATA_FILE.read_text(encoding="utf-8").splitlines()
    # ID начинаем с 1 и дальше по количеству строк
    return len(rows) + 1


def append_message(msg_id: int, ts: str, ip: str, text_plain: str) -> None:
    """Сохраняем в CSV зашифрованный текст."""
    ensure_csv_exists()
    text_enc = encrypt(text_plain, sid=SID)

    with DATA_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([msg_id, ts, ip, text_enc])


def read_all_messages() -> List[Dict[str, Any]]:
    """Читаем CSV и отдаём в виде списка объектов. Текст расшифровываем."""
    ensure_csv_exists()

    messages: List[Dict[str, Any]] = []
    with DATA_FILE.open("r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            if len(row) != 4:
                # на случай ручной порчи файла
                continue

            msg_id, ts, ip, text_enc = row
            try:
                text_plain = decrypt(text_enc, sid=SID) if text_enc != "" else ""
            except Exception:
                text_plain = "<ошибка расшифровки>"

            messages.append(
                {
                    "id": int(msg_id),
                    "datetime": ts,
                    "ip": ip,
                    "text": text_plain,
                }
            )

    return messages


@app.route(f"/{SID}", methods=["GET", "POST"])
def page_by_sid():
    ip = request.remote_addr or "unknown"
    log_event(f"{ip} {request.method} /{SID}")

    if request.method == "GET":
        return render_template("form.html")

    text = request.form.get("text", "")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg_id = next_message_id()

    try:
        append_message(msg_id, ts, ip, text)
    except Exception:

        return "Ошибка сохранения сообщения", 500

    return render_template("saved.html", msg=text)


@app.route("/reset", methods=["GET"])
def reset():
    ip = request.remote_addr or "unknown"
    log_event(f"{ip} GET /reset")

    DATA_FILE.write_text("", encoding="utf-8")
    return render_template("reset.html")


@app.route("/get_all.json", methods=["GET"])
def get_all():
    ip = request.remote_addr or "unknown"
    log_event(f"{ip} GET /get_all.json")

    messages = read_all_messages()
    return jsonify({"messages": messages})


if __name__ == "__main__":
    ensure_csv_exists()
    print(f"Server started: http://{APP_HOST}:{APP_PORT}/{SID}")
    app.run(host=APP_HOST, port=APP_PORT, debug=False)
