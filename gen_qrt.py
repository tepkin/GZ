import customtkinter as ctk
import qrcode
from tkinter import filedialog
from PIL import Image
import os

# Настройки темы
ctk.set_appearance_mode("dark")  
ctk.set_default_color_theme("blue")  

class QRApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Генератор QR-кодов")
        self.geometry("600x700")
        self.resizable(True, True)
        
        self.current_qr_image = None 
        self.placeholder_text = "Вставьте ссылку для генерации QR-кода..."
        self.is_placeholder = True

        # Настройка grid для адаптивности
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # --- Интерфейс ---
        
        self.title_label = ctk.CTkLabel(self, text="Генератор QR-кодов", font=("Segoe UI", 24, "bold"))
        self.title_label.grid(row=0, column=0, pady=(20, 10), padx=20, sticky="ew")

        self.text_input = ctk.CTkTextbox(self, height=80, font=("Segoe UI", 14), corner_radius=10)
        self.text_input.grid(row=1, column=0, padx=20, pady=5, sticky="ew")
        self.text_input.insert("1.0", self.placeholder_text)
        
        # Обработчики для placeholder
        self.text_input.bind("<FocusIn>", self.clear_placeholder)
        self.text_input.bind("<FocusOut>", self.set_placeholder)
        

        self.text_input.bind("<Control-Key>", self.ctrl_key_handler)

        self.generate_btn = ctk.CTkButton(self, text="⚡ Сгенерировать предпросмотр", font=("Segoe UI", 16, "bold"), 
                                          height=40, corner_radius=10, command=self.generate_qr)
        self.generate_btn.grid(row=2, column=0, pady=10, padx=20, sticky="ew")

        self.preview_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.preview_frame.grid(row=3, column=0, pady=10, padx=20, sticky="nsew")
        self.preview_frame.grid_columnconfigure(0, weight=1)
        self.preview_frame.grid_rowconfigure(0, weight=1)
        
        self.preview_label = ctk.CTkLabel(self.preview_frame, text="Здесь появится QR-код", font=("Segoe UI", 14), text_color="gray")
        self.preview_label.grid(row=0, column=0, sticky="nsew")

        self.save_btn = ctk.CTkButton(self, text="💾 Сохранить на компьютер", font=("Segoe UI", 16, "bold"), 
                                      height=40, corner_radius=10, fg_color="#2b7a78", hover_color="#1a5a5a",
                                      state="disabled", command=self.save_qr)
        self.save_btn.grid(row=4, column=0, pady=10, padx=20, sticky="ew")

        self.status_label = ctk.CTkLabel(self, text="Готов к работе", font=("Segoe UI", 12), text_color="gray")
        self.status_label.grid(row=5, column=0, pady=(0, 20), padx=20)

    # --- Placeholder ---
    def clear_placeholder(self, event=None):
        if self.is_placeholder:
            self.text_input.delete("1.0", "end")
            self.is_placeholder = False
    
    def set_placeholder(self, event=None):
        if not self.is_placeholder and self.text_input.get("1.0", "end-1c").strip() == "":
            self.text_input.insert("1.0", self.placeholder_text)
            self.is_placeholder = True
    
    # ✅ КЛЮЧЕВОЕ РЕШЕНИЕ: Обработчик Ctrl+клавиша через keycode
    def ctrl_key_handler(self, event):
        """
        Перехватывает любую комбинацию Ctrl+клавиша.
        event.keycode - это физический код клавиши и одинаковый для любой раскладки.
        
        Windows keycodes (стандартные):
        - 67 = клавиша C (и русская 'С')
        - 86 = клавиша V (и русская 'М')
        - 88 = клавиша X (и русская 'Ч')
        - 65 = клавиша A (и русская 'Ф') - для Ctrl+A
        """
        keycode = event.keycode
        
        if keycode == 86:  # V / М - ВСТАВКА
            self.do_paste()
            return "break"  # Останавливаем обработку, чтобы не было дублирования
        elif keycode == 67:  # C / С - КОПИРОВАНИЕ
            self.do_copy()
            return "break"
        elif keycode == 88:  # X / Ч - ВЫРЕЗАНИЕ
            self.do_cut()
            return "break"
        elif keycode == 65:  # A / Ф - ВЫДЕЛИТЬ ВСЁ
            self.text_input.tag_add("sel", "1.0", "end")
            return "break"
        
        return None
    
    def do_paste(self):
        """Вставка из буфера обмена"""
        try:
            clipboard_text = self.clipboard_get()
            # Если был placeholder - очищаем поле
            if self.is_placeholder:
                self.text_input.delete("1.0", "end")
                self.is_placeholder = False
            # Вставляем текст в текущую позицию курсора
            self.text_input.insert("insert", clipboard_text)
        except Exception as e:
            print(f"Ошибка вставки: {e}")
    
    def do_copy(self):
        """Копирование в буфер обмена"""
        try:
            selection = self.text_input.get("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(selection)
        except Exception:
            pass  # Ничего не выделено
    
    def do_cut(self):
        """Вырезание в буфер обмена"""
        try:
            selection = self.text_input.get("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(selection)
            self.text_input.delete("sel.first", "sel.last")
            if self.text_input.get("1.0", "end-1c").strip() == "":
                self.set_placeholder()
        except Exception:
            pass

    def generate_qr(self):
        data = self.text_input.get("1.0", "end-1c").strip()
        
        if not data or data == self.placeholder_text:
            self.status_label.configure(text="⚠️ Пожалуйста, введите данные", text_color="#ff5c5c")
            return

        self.status_label.configure(text="⏳ Генерация...", text_color="yellow")
        self.update()

        try:
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_H,
                box_size=10,
                border=4,
            )
            qr.add_data(data)
            qr.make(fit=True)
            
            img_pil = qr.make_image(fill_color="black", back_color="white")
            img_rgb = img_pil.convert("RGB")
            self.current_qr_image = img_rgb 
            
            img_preview = img_rgb.copy()
            img_preview.thumbnail((300, 300))
            
            ctk_image = ctk.CTkImage(light_image=img_preview, dark_image=img_preview, 
                                     size=(img_preview.width, img_preview.height))
            
            self.preview_label.configure(text="", image=ctk_image)
            self.save_btn.configure(state="normal")
            self.status_label.configure(text="✅ QR-код создан! Можете сохранить.", text_color="#4caf50")
            
        except Exception as e:
            self.status_label.configure(text=f"❌ Ошибка: {e}", text_color="#ff5c5c")
            import traceback
            traceback.print_exc()

    def save_qr(self):
        if not self.current_qr_image:
            return
        
        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
        if not os.path.exists(desktop_path):
            desktop_path = os.path.join(os.path.expanduser("~"), "Рабочий стол")

        file_path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG изображения", "*.png")],
            initialdir=desktop_path,
            initialfile="qr_code.png",
            title="Сохранить QR-код"
        )
        
        if file_path:
            try:
                self.current_qr_image.save(file_path)
                self.status_label.configure(text=f"✅ Успешно сохранено: {os.path.basename(file_path)}", text_color="#4caf50")
            except Exception as e:
                self.status_label.configure(text=f"❌ Ошибка сохранения: {e}", text_color="#ff5c5c")

if __name__ == "__main__":
    app = QRApp()
    app.mainloop()
