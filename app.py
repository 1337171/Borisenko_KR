from __future__ import annotations

import tkinter as tk
from tkinter import filedialog
from pathlib import Path

from cypher import encrypt, decrypt, DEFAULT_SID


LINES_OUTPUT = 14  # 10 + рекурсивная сумма цифр 70200859 = 14
LINES_INPUT = 6    # 3 + (70200859 % 4) = 6


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Задание 2 — шифратор/дешифратор (tkinter)")
        self.geometry("920x650")

        self.current_file: Path | None = None

        # --- Верхняя панель кнопок ---
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=8)

        self.btn_open = tk.Button(top, text="Открыть файл", command=self.open_file)
        self.btn_open.pack(side="left")

        self.btn_encrypt_save = tk.Button(top, text="Зашифровать и сохранить", command=self.encrypt_and_save)
        self.btn_encrypt_save.pack(side="left", padx=8)

        self.btn_save_as = tk.Button(top, text="Сохранить как...", command=self.save_as)
        self.btn_save_as.pack(side="left")

        # --- Поле вывода (расшифрованный текст) ---
        out_frame = tk.LabelFrame(self, text="Расшифрованное содержимое файла")
        out_frame.pack(fill="both", expand=True, padx=10, pady=6)

        self.out_text = tk.Text(out_frame, height=LINES_OUTPUT, wrap="none", state="disabled")
        self.out_text.pack(side="left", fill="both", expand=True)

        self.out_scroll_y = tk.Scrollbar(out_frame, orient="vertical", command=self.out_text.yview)
        self.out_text.configure(yscrollcommand=self.out_scroll_y.set)

        self.out_scroll_x = tk.Scrollbar(out_frame, orient="horizontal", command=self.out_text.xview)
        self.out_text.configure(xscrollcommand=self.out_scroll_x.set)
        self.out_scroll_x.pack(side="bottom", fill="x")

        # Вертикальный скролл добавляем только если будет нужен
        self._out_scroll_visible = False

        # --- Поле ввода новых строк ---
        in_frame = tk.LabelFrame(self, text="Добавить строки (обычный текст, будет зашифрован при сохранении)")
        in_frame.pack(fill="both", padx=10, pady=6)

        self.in_text = tk.Text(in_frame, height=LINES_INPUT, wrap="word")
        self.in_text.pack(fill="both", expand=True, padx=6, pady=6)

        add_btn_frame = tk.Frame(self)
        add_btn_frame.pack(fill="x", padx=10)

        self.btn_add = tk.Button(add_btn_frame, text="Добавить", command=self.add_lines)
        self.btn_add.pack(side="left")

        # --- Строка состояния (ошибки и сообщения) ---
        self.status_var = tk.StringVar(value="Готово.")
        status = tk.Label(self, textvariable=self.status_var, anchor="w", fg="red")
        status.pack(fill="x", padx=10, pady=8)

        # Автооткрытие encrypt.txt при старте (если есть)
        self.open_default()

    # ---------------- UI helpers ----------------

    def set_status(self, msg: str, is_error: bool = True) -> None:
        self.status_var.set(msg)
        # цвет можно не менять, но пусть ошибки будут краснее по смыслу
        # в tkinter проще оставить один цвет, поэтому держим "fg=red" у label

    def _set_out_text(self, text: str) -> None:
        self.out_text.configure(state="normal")
        self.out_text.delete("1.0", "end")
        self.out_text.insert("1.0", text)
        self.out_text.configure(state="disabled")
        self.after(50, self._update_scroll_visibility)

    def _update_scroll_visibility(self) -> None:
        """
        Скролл появляется только если нужно.
        Проверяем: если весь текст помещается по вертикали, убираем вертикальный скролл.
        """
        # yview возвращает (start_fraction, end_fraction)
        start, end = self.out_text.yview()
        need = (end - start) < 0.999

        if need and not self._out_scroll_visible:
            self.out_scroll_y.pack(side="right", fill="y")
            self._out_scroll_visible = True
        elif not need and self._out_scroll_visible:
            self.out_scroll_y.pack_forget()
            self._out_scroll_visible = False

    # ---------------- File operations ----------------

    def open_default(self) -> None:
        default = Path(__file__).resolve().parent / "encrypt.txt"
        if default.exists():
            self.load_file(default)
        else:
            self.set_status("Файл encrypt.txt не найден. Можно открыть файл вручную.", is_error=False)

    def open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Открыть txt-файл",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        self.load_file(Path(path))

    def load_file(self, path: Path) -> None:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            self.set_status("не удалось открыть файл")
            return

        # Пытаемся расшифровать построчно. Если в файле обычный текст, decrypt может упасть.
        # В задании предполагается работа с теми данными, которые модуль поддерживает.
        decoded_lines = []
        for idx, raw in enumerate(lines, start=1):
            try:
                decoded = decrypt(raw, sid=DEFAULT_SID) if raw != "" else ""
            except Exception:
                self.set_status(f"файл содержит недопустимые символы на стр. №{idx}")
                return
            decoded_lines.append(decoded)

        self.current_file = path
        numbered = self._number_lines(decoded_lines)
        self._set_out_text(numbered)
        self.set_status(f"Открыт файл: {path.name}", is_error=False)

    def encrypt_and_save(self) -> None:
        if self.current_file is None:
            self.set_status("не удалось открыть файл")
            return
        self._save_to_path(self.current_file)

    def save_as(self) -> None:
        default_name = "encrypt_2.txt"
        path = filedialog.asksaveasfilename(
            title="Сохранить как...",
            defaultextension=".txt",
            initialfile=default_name,
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        self._save_to_path(Path(path))

    def _save_to_path(self, path: Path) -> None:
        # Берём текущее расшифрованное содержимое из out_text, но без нумерации
        decoded_lines = self._get_out_lines_without_numbers()

        # Зашифровываем построчно
        enc_lines = []
        for idx, line in enumerate(decoded_lines, start=1):
            try:
                enc_lines.append(encrypt(line, sid=DEFAULT_SID) if line != "" else "")
            except Exception:
                self.set_status(f"файл содержит недопустимые символы на стр. №{idx}")
                return

        try:
            path.write_text("\n".join(enc_lines) + ("\n" if enc_lines else ""), encoding="utf-8")
        except Exception:
            self.set_status("файл недоступен для записи")
            return

        # После сохранения считаем файл текущим и перезагрузим его, чтобы убедиться, что всё консистентно
        self.current_file = path
        self.set_status(f"Сохранено: {path.name}", is_error=False)

    # ---------------- Add lines ----------------

    def add_lines(self) -> None:
        raw = self.in_text.get("1.0", "end").splitlines()
        # удаляем пустые строки в конце и совсем пустой ввод
        raw = [line for line in raw if line.strip() != ""]
        if not raw:
            self.set_status("Нечего добавлять.", is_error=False)
            return

        # Проверим, что строки состоят из допустимых символов для нашего шифра
        for idx, line in enumerate(raw, start=1):
            try:
                encrypt(line, sid=DEFAULT_SID)
            except Exception:
                self.set_status(f"файл содержит недопустимые символы на стр. №{idx}")
                return

        # Добавляем в конец текущего decoded текста
        current_lines = self._get_out_lines_without_numbers()
        current_lines.extend(raw)

        self._set_out_text(self._number_lines(current_lines))
        self.in_text.delete("1.0", "end")
        self.set_status("Строки добавлены. Нажмите 'Зашифровать и сохранить'.", is_error=False)

    # ---------------- Formatting helpers ----------------

    @staticmethod
    def _number_lines(lines: list[str]) -> str:
        width = len(str(max(1, len(lines))))
        out = []
        for i, line in enumerate(lines, start=1):
            out.append(f"{str(i).rjust(width)}. {line}")
        return "\n".join(out)

    def _get_out_lines_without_numbers(self) -> list[str]:
        text = self.out_text.get("1.0", "end").splitlines()
        # Ожидаем формат: " 1. текст"
        out = []
        for line in text:
            if ". " in line:
                # режем только первую ". "
                prefix, rest = line.split(". ", 1)
                # prefix может быть числом с пробелами
                if prefix.strip().isdigit():
                    out.append(rest)
                else:
                    out.append(line)
            else:
                out.append(line)
        return out


if __name__ == "__main__":
    App().mainloop()
