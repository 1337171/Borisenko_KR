from __future__ import annotations

import ast
import string
from pathlib import Path
from typing import Any, Dict, Tuple

DEFAULT_SID = 70200859  # мой ID студента


def encrypt(message: str, sid: int = DEFAULT_SID) -> str:
    return _caesar(message, sid=sid, direction=+1)


def decrypt(message: str, sid: int = DEFAULT_SID) -> str:
    return _caesar(message, sid=sid, direction=-1)


def _alphabet() -> str:
    # Русский алфавит без "ё" (как в примере из методички)
    ru_lower = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
    ru_upper = ru_lower.upper()
    return (
        "0123456789"
        + ru_lower
        + ru_upper
        + string.ascii_lowercase
        + string.ascii_uppercase
        + string.punctuation
        + " "
    )


def _shift(sid: int) -> int:
    return int(sid) % 11


def _build_maps(shift: int) -> Tuple[Dict[str, str], Dict[str, str]]:
    alpha = _alphabet()
    n = len(alpha)

    enc_map: Dict[str, str] = {}
    dec_map: Dict[str, str] = {}

    for i, ch in enumerate(alpha):
        enc_map[ch] = alpha[(i + shift) % n]
        dec_map[ch] = alpha[(i - shift) % n]

    return enc_map, dec_map


def _caesar(message: str, sid: int, direction: int) -> str:
    if not isinstance(message, str):
        raise TypeError("message должен быть строкой")

    shift = _shift(sid)
    enc_map, dec_map = _build_maps(shift)
    mapping = enc_map if direction > 0 else dec_map

    out = []
    for ch in message:
        if ch not in mapping:
            raise ValueError(f"Недопустимый символ {ch!r}")
        out.append(mapping[ch])
    return "".join(out)


def _parse_call(line: str, expected_func: str) -> Tuple[Tuple[Any, ...], Dict[str, Any]]:
    node = ast.parse(line, mode="eval").body
    if not isinstance(node, ast.Call):
        raise ValueError("Не вызов функции")
    if not isinstance(node.func, ast.Name) or node.func.id != expected_func:
        raise ValueError("Другая функция")

    args = tuple(ast.literal_eval(a) for a in node.args)
    kwargs = {kw.arg: ast.literal_eval(kw.value) for kw in node.keywords}
    return args, kwargs


def _process_file(in_path: Path, out_path: Path, func_name: str) -> None:
    fn = encrypt if func_name == "encrypt" else decrypt

    if not in_path.exists():
        out_path.write_text("", encoding="utf-8")
        print(f"[ФАЙЛ] {in_path.name} не найден — {out_path.name} создан пустым.")
        return

    src_lines = in_path.read_text(encoding="utf-8").splitlines()
    results = []

    for raw in src_lines:
        line = raw  # сохраняем пробелы как есть
        if line == "":
            results.append("")
            continue

        try:
            args, kwargs = _parse_call(line.strip(), func_name)  # strip только для парсинга
            res = fn(*args, **kwargs)
        except Exception:
            res = fn(line)

        results.append(res)

    out_path.write_text("\n".join(results) + ("\n" if results else ""), encoding="utf-8")

    print(f"[ФАЙЛ] {in_path.name} -> {out_path.name}")
    for i, (src, dst) in enumerate(zip(src_lines, results), start=1):
        print(f"  {i:02d}) {src}  =>  {dst}")


if __name__ == "__main__":
    sid_me = DEFAULT_SID
    print(f"DEFAULT_SID = {sid_me}, shift = {sid_me % 11}")
    print("-" * 60)

    tests_encrypt = ["Привет, мир!", "abcXYZ", "0123456789"]
    tests_decrypt = [
        encrypt("Тест", sid=sid_me),
        encrypt("A-z_9", sid=sid_me),
        encrypt("эюяАБВГ", sid=sid_me),
    ]

    print("[ТЕСТЫ] encrypt")
    for t in tests_encrypt:
        print(f"  encrypt({t!r}) = {encrypt(t, sid=sid_me)!r}")

    print("[ТЕСТЫ] decrypt")
    for t in tests_decrypt:
        print(f"  decrypt({t!r}) = {decrypt(t, sid=sid_me)!r}")

    demo_sid = 70525968
    demo = "э"
    print(f"[ДЕМО] encrypt({demo!r}, sid={demo_sid}) = {encrypt(demo, sid=demo_sid)!r}")

    print("-" * 60)

    base = Path(__file__).resolve().parent
    _process_file(base / "encrypt.txt", base / "encrypt_result.txt", "encrypt")
    _process_file(base / "decrypt.txt", base / "decrypt_result.txt", "decrypt")
