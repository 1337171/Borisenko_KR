from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk
from typing import List, Optional

from cypher import DEFAULT_SID, decrypt, encrypt


# --- Индивидуальные настройки ---
SID = DEFAULT_SID  # 70200859
TIME_FMT = "%Y-%m-%d %H:%M:%S"

DEFAULT_CSV = Path(__file__).resolve().parent / "messages.csv"


@dataclass
class MessageRow:
    dt: str
    ip: str
    text_enc: str  # в файле хранится зашифрованный текст


class AdminApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Задание 4 — Административное приложение (messages.csv)")
        self.geometry("1100x650")

        self.current_file: Optional[Path] = None
        self.rows: List[MessageRow] = []

        # для синхронизации с сервером (если сервер изменил messages.csv)
        self._file_mtime: Optional[float] = None
        self._ignore_next_change: bool = False

        # для управления кнопками ▲ ▼ ✖
        self._hover_item: Optional[str] = None
        self._leave_job: Optional[str] = None

        self._build_ui()
        self._open_default()

        # периодическая проверка изменений файла (сервер <-> админка)
        self.after(1000, self._poll_external_changes)

    # ---------------- Интерфейс ----------------

    def _build_ui(self) -> None:
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=8)

        tk.Button(top, text="Открыть CSV", command=self.open_csv).pack(side="left")
        tk.Button(top, text="Создать CSV", command=self.create_csv).pack(side="left", padx=8)
        tk.Button(top, text="Обновить", command=self.reload_current).pack(side="left")

        tk.Label(top, text="   Файл: ").pack(side="left", padx=(12, 0))
        self.lbl_file = tk.Label(top, text="(не выбран)", anchor="w")
        self.lbl_file.pack(side="left", fill="x", expand=True)

        table_frame = tk.LabelFrame(self, text="Сообщения из messages.csv (расшифровка через cypher.py)")
        table_frame.pack(fill="both", expand=True, padx=10, pady=6)

        columns = ("id", "dt", "ip", "text")
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="tree headings",
            selectmode="browse",
            height=18,
        )

        # Левое поле (#0) используем для появления кнопок ▲ ▼ ✖
        self.tree.heading("#0", text="")
        self.tree.column("#0", width=46, stretch=False)

        self.tree.heading("id", text="id")
        self.tree.heading("dt", text="datetime")
        self.tree.heading("ip", text="ip")
        self.tree.heading("text", text="text (расшифрованный)")

        self.tree.column("id", width=60, anchor="center", stretch=False)
        self.tree.column("dt", width=170, anchor="w", stretch=False)
        self.tree.column("ip", width=120, anchor="w", stretch=False)
        self.tree.column("text", width=700, anchor="w", stretch=True)

        self.v_scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self._yview_and_update)
        self.tree.configure(yscrollcommand=self.v_scroll.set)

        self.tree.pack(side="left", fill="both", expand=True)
        self.v_scroll.pack(side="right", fill="y")

        # события таблицы
        self.tree.bind("<Motion>", self._on_mouse_move)
        self.tree.bind("<Leave>", self._on_mouse_leave)

        # прокрутка (чтобы кнопки не “отставали”)
        self.tree.bind("<MouseWheel>", self._on_mousewheel)        # Windows
        self.tree.bind("<Button-4>", self._on_mousewheel_linux)    # Linux
        self.tree.bind("<Button-5>", self._on_mousewheel_linux)    # Linux

        # панель кнопок для строки
        self.actions = tk.Frame(self.tree, bd=0)
        self.btn_up = tk.Button(self.actions, text="▲", width=2, command=self._move_up)
        self.btn_down = tk.Button(self.actions, text="▼", width=2, command=self._move_down)
        self.btn_del = tk.Button(self.actions, text="✖", width=2, command=self._delete_row)

        self.btn_up.pack(side="left")
        self.btn_down.pack(side="left", padx=2)
        self.btn_del.pack(side="left")

        self.actions.place_forget()

        # блок добавления новой строки (ip = admin)
        add_frame = tk.LabelFrame(self, text="Добавить новое сообщение (ip = admin)")
        add_frame.pack(fill="x", padx=10, pady=6)

        tk.Label(add_frame, text="Текст сообщения:").pack(side="left", padx=(8, 6))
        self.entry_text = tk.Entry(add_frame)
        self.entry_text.pack(side="left", fill="x", expand=True, padx=(0, 8))

        tk.Button(add_frame, text="Добавить", command=self.add_message).pack(side="left", padx=(0, 8))

        # строка статуса
        self.status_var = tk.StringVar(value="Готово.")
        tk.Label(self, textvariable=self.status_var, anchor="w", fg="red").pack(fill="x", padx=10, pady=8)

    def set_status(self, msg: str) -> None:
        self.status_var.set(msg)

    # ---------------- Работа с CSV ----------------

    def _open_default(self) -> None:
        self.current_file = DEFAULT_CSV
        self.lbl_file.configure(text=str(DEFAULT_CSV.name))
        if DEFAULT_CSV.exists():
            self.load_csv(DEFAULT_CSV)
        else:
            self.rows = []
            self._render_table()
            self._update_mtime()
            self.set_status("messages.csv не найден. Можно создать его кнопкой 'Создать CSV'.")

    def open_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="Открыть CSV-файл",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return

        p = Path(path)
        if p.suffix.lower() != ".csv":
            self.set_status("Нужно выбрать файл формата *.csv")
            return

        self.load_csv(p)

    def create_csv(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Создать CSV-файл",
            defaultextension=".csv",
            initialfile="messages.csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return

        p = Path(path)
        if p.suffix.lower() != ".csv":
            p = p.with_suffix(".csv")

        try:
            p.write_text("", encoding="utf-8")
        except Exception:
            self.set_status("Не удалось создать CSV-файл (нет прав или файл занят).")
            return

        self.load_csv(p)
        self.set_status(f"CSV создан: {p.name}")

    def reload_current(self) -> None:
        if self.current_file is None:
            self.set_status("Файл не выбран.")
            return
        self.load_csv(self.current_file)

    def load_csv(self, path: Path) -> None:
        self.current_file = path
        self.lbl_file.configure(text=str(path.name))

        if not path.exists():
            self.rows = []
            self._render_table()
            self._update_mtime()
            self.set_status("CSV-файл не найден. Можно создать новый.")
            return

        try:
            with path.open("r", newline="", encoding="utf-8") as f:
                reader = csv.reader(f)
                raw_rows = [r for r in reader if r]
        except Exception:
            self.set_status("Не удалось открыть CSV-файл.")
            return

        parsed: List[MessageRow] = []
        for r in raw_rows:
            if len(r) != 4:
                continue
            _id, dt, ip, text_enc = r
            parsed.append(MessageRow(dt=dt, ip=ip, text_enc=text_enc))

        self.rows = parsed
        self._render_table()
        self._update_mtime()
        self.set_status(f"Открыт файл: {path.name}")

    def _save_rows(self) -> bool:
        if self.current_file is None:
            self.set_status("Файл не выбран.")
            return False

        # важно: сохраняем с перенумерацией id, чтобы сервер корректно добавлял новые сообщения
        out_rows = []
        for i, r in enumerate(self.rows, start=1):
            out_rows.append([i, r.dt, r.ip, r.text_enc])

        try:
            self._ignore_next_change = True
            with self.current_file.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerows(out_rows)
        except Exception:
            self.set_status("CSV-файл недоступен для записи (занят или нет прав).")
            return False
        finally:
            self._update_mtime()

        return True

    def _update_mtime(self) -> None:
        try:
            if self.current_file and self.current_file.exists():
                self._file_mtime = self.current_file.stat().st_mtime
            else:
                self._file_mtime = None
        except Exception:
            self._file_mtime = None

    # ---------------- Отрисовка таблицы ----------------

    def _render_table(self) -> None:
        for iid in self.tree.get_children():
            self.tree.delete(iid)

        for i, r in enumerate(self.rows, start=1):
            try:
                text_plain = decrypt(r.text_enc, sid=SID) if r.text_enc != "" else ""
            except Exception:
                text_plain = "<ошибка расшифровки>"

            self.tree.insert(
                "",
                "end",
                iid=str(i),
                text="",
                values=(i, r.dt, r.ip, text_plain),
            )

        self.actions.place_forget()
        self._hover_item = None

    # ---------------- Добавление сообщения ----------------

    def add_message(self) -> None:
        if self.current_file is None:
            self.set_status("Сначала выберите или создайте CSV-файл.")
            return

        text_plain = self.entry_text.get().strip()
        if text_plain == "":
            self.set_status("Пустое сообщение не добавляю.")
            return

        # проверка допустимости символов через encrypt (по правилам шифра)
        try:
            text_enc = encrypt(text_plain, sid=SID)
        except Exception:
            self.set_status("Сообщение содержит недопустимые символы для шифрования.")
            return

        now = datetime.now().strftime(TIME_FMT)
        self.rows.append(MessageRow(dt=now, ip="admin", text_enc=text_enc))

        if self._save_rows():
            self.entry_text.delete(0, "end")
            self._render_table()
            self.set_status("Сообщение добавлено (ip = admin).")

    # ---------------- Кнопки ▲ ▼ ✖ при наведении ----------------

    def _yview_and_update(self, *args) -> None:
        self.tree.yview(*args)
        self._update_actions_position()

    def _on_mousewheel(self, event) -> None:
        self.tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
        self._update_actions_position()

    def _on_mousewheel_linux(self, event) -> None:
        if event.num == 4:
            self.tree.yview_scroll(-1, "units")
        elif event.num == 5:
            self.tree.yview_scroll(1, "units")
        self._update_actions_position()

    def _widget_under_pointer(self) -> Optional[tk.Widget]:
        return self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery())

    def _is_descendant(self, w: Optional[tk.Widget], parent: tk.Widget) -> bool:
        while w is not None:
            if w == parent:
                return True
            w = w.master
        return False

    def _pointer_inside_tree_or_actions(self) -> bool:
        w = self._widget_under_pointer()
        return self._is_descendant(w, self.tree) or self._is_descendant(w, self.actions)

    def _on_mouse_move(self, event) -> None:
        item = self.tree.identify_row(event.y)

        if not item:
            # курсор может быть на панели кнопок — в этом случае ничего не прячем
            if self._pointer_inside_tree_or_actions():
                return
            self.actions.place_forget()
            self._hover_item = None
            return

        if item != self._hover_item:
            self._hover_item = item
            self._update_actions_position()

    def _on_mouse_leave(self, event) -> None:
        # небольшая задержка, чтобы курсор мог попасть на кнопки и они не пропали
        if self._leave_job is not None:
            self.after_cancel(self._leave_job)
        self._leave_job = self.after(10, self._hide_actions_if_needed)

    def _hide_actions_if_needed(self) -> None:
        self._leave_job = None
        if self._pointer_inside_tree_or_actions():
            return
        self.actions.place_forget()
        self._hover_item = None

    def _update_actions_position(self) -> None:
        if not self._hover_item:
            self.actions.place_forget()
            return

        bbox = self.tree.bbox(self._hover_item)
        if not bbox:
            self.actions.place_forget()
            return

        _, y, _, _ = bbox
        self.actions.place(x=2, y=y + 1)

        children = self.tree.get_children()
        idx = children.index(self._hover_item)
        last = len(children) - 1

        # по методичке: если первое/последнее — стрелки неактивны
        self.btn_up.configure(state=("disabled" if idx == 0 else "normal"))
        self.btn_down.configure(state=("disabled" if idx == last else "normal"))

    def _current_index(self) -> Optional[int]:
        if not self._hover_item:
            return None
        try:
            return self.tree.get_children().index(self._hover_item)
        except Exception:
            return None

    def _move_up(self) -> None:
        idx = self._current_index()
        if idx is None or idx <= 0:
            return

        self.rows[idx - 1], self.rows[idx] = self.rows[idx], self.rows[idx - 1]
        if self._save_rows():
            self._render_table()
            # после сохранения/перерисовки хотим остаться на том же сообщении, но выше
            self._hover_item = str(idx)  # 1-based iid
            self._update_actions_position()
            self.set_status("Строка перемещена вверх.")

    def _move_down(self) -> None:
        idx = self._current_index()
        if idx is None or idx >= len(self.rows) - 1:
            return

        self.rows[idx + 1], self.rows[idx] = self.rows[idx], self.rows[idx + 1]
        if self._save_rows():
            self._render_table()
            self._hover_item = str(idx + 2)  # 1-based iid
            self._update_actions_position()
            self.set_status("Строка перемещена вниз.")

    def _delete_row(self) -> None:
        idx = self._current_index()
        if idx is None:
            return

        del self.rows[idx]
        if self._save_rows():
            self._render_table()
            self.set_status("Строка удалена.")

    # ---------------- Синхронизация с сервером ----------------

    def _poll_external_changes(self) -> None:
        try:
            if self.current_file and self.current_file.exists():
                mtime = self.current_file.stat().st_mtime
                if self._file_mtime is not None and mtime != self._file_mtime:
                    if self._ignore_next_change:
                        self._ignore_next_change = False
                        self._update_mtime()
                    else:
                        # сервер мог дописать/стереть файл — перечитываем
                        self.load_csv(self.current_file)
        except Exception:
            pass

        self.after(1000, self._poll_external_changes)


if __name__ == "__main__":
    AdminApp().mainloop()