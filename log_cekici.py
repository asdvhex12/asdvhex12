#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import re
import csv
import json
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QTableWidget, QTableWidgetItem,
                             QTextEdit, QPushButton, QLineEdit, QLabel, 
                             QStatusBar, QMessageBox, QProgressBar, QHeaderView,
                             QTabWidget, QGraphicsDropShadowEffect, QFrame, QFileDialog)
from PyQt5.QtCore import QThread, pyqtSignal, Qt
from PyQt5.QtGui import QColor

import sys
from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QPushButton
from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("URL Butonu Örneği")
        self.setGeometry(100, 100, 400, 200)

        # Ana widget ve layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # Buton oluşturma
        self.btn_url = QPushButton("Tıkla ve Siteye Git")
        self.btn_url.clicked.connect(self.open_url)
        
        # Butonu layout'a ekle
        layout.addWidget(self.btn_url)

    def open_url(self):
        # Açmak istediğin URL'yi buraya yaz
        url = QUrl("https://pixeldrain.com/u/NQqdUXCW")
        # Varsayılan tarayıcıda açar
        QDesktopServices.openUrl(url)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

import streamlit as st

st.set_page_config(page_title="Dosya Arama Aracı", layout="centered")

st.title("TXT Dosyası Yükle ve Ara")

# 1. Dosya Yükleme Butonu (Masaüstünden Seç)
st.subheader("1. Dosyanı Yükle")
uploaded_file = st.file_uploader("Bir TXT dosyası seçin", type=["txt"])

# 2. Arama Çubuğu (Yukarı bişey yazayım kısmı)
st.subheader("2. Dosya İçinde Ara")
search_query = st.text_input("Aramak istediğiniz kelimeyi girin:")

if uploaded_file is not None:
    # Dosyayı oku
    stringio = uploaded_file.getvalue().decode("utf-8")
    lines = stringio.splitlines() # Satırlara böl
    
    st.success(f"Dosya yüklendi! Toplam {len(lines)} satır bulundu.")
    
    if search_query:
        # Arama işlemini yap (Enter'a basıldığında bu blok çalışır)
        results = [line for line in lines if search_query.lower() in line.lower()]
        
        if results:
            st.write(f"**Bulunan Sonuçlar ({len(results)} satır):**")
            # Bulunan sonuçları ekranda göster (çok fazla varsa ilk 100 tanesini)
            st.code("\n".join(results[:100]), language="text")
        else:
            st.warning("Aranan kelime dosya içinde bulunamadı.")

# ================= API URL =================
BASE_API_URL = ""

# ================= KESİN ÇÖZÜM PARSE MOTORU =================
class LogParser:
    @staticmethod
    def parse_log(response_text):
        combos = []
        lines_to_check = []

        # 1. JSON kontrolü ve verileri toplama
        try:
            data = json.loads(response_text)
            def extract_values(obj):
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        extract_values(v)
                elif isinstance(obj, list):
                    for item in obj:
                        extract_values(item)
                elif isinstance(obj, str):
                    lines_to_check.extend(obj.split('\n'))
            extract_values(data)
        except:
            pass

        raw_lines = response_text.replace("<br>", "\n").replace("<br/>", "\n").split('\n')
        lines_to_check.extend(raw_lines)

        blacklist = {"host", "user-agent", "accept", "referer", "origin", "cookie", "date", "server", "content-type", "connection", "pragma", "cache-control", "authorization", "aranan_domain", "bulunan_kayit_sayisi", "auth", "sonuclar"}

        for line in lines_to_check:
            line = line.strip()
            if not line: continue

            # Tırnak ve gereksiz karakterleri temizle
            line = re.sub(r'^[\[\]{}"\']+|[\[\]{}"\']+$', '', line).strip()

            # Eğer satırda link ve içinde şifre/user yapısı varsa (örn: .../Login:kullanici:sifre)
            # URL'yi ayıkla, sağ taraftaki kullanıcı:sifre kısmını al
            if "://" in line:
                # '://' den sonraki kısımdan devam et
                parts = line.split("://", 1)
                if len(parts) > 1:
                    rem = parts[1]
                    # Eğer içinde iki nokta üst üste varsa, en sağdaki yapıları yakalamaya çalışalım
                    # Genelde format: domain.com/yol/kullanici:sifre şeklindedir
                    if ":" in rem:
                        # Son ':' işaretine göre bölmeyi deneyelim veya sağdaki user:pass'i alalım
                        last_colon_idx = rem.rfind(":")
                        if last_colon_idx != -1:
                            # Geriye doğru kullanıcı adını bulmak için slash '/' kontrolü yapalım
                            sub_str = rem[:last_colon_idx]
                            user_colon_idx = sub_str.rfind(":")
                            if user_colon_idx != -1:
                                u = sub_str[user_colon_idx+1:].strip().strip('"\'/\\')
                                p = rem[last_colon_idx+1:].strip().strip('"\'/\\')
                                if len(u) > 1 and len(p) > 0 and u.lower() not in blacklist:
                                    combos.append((u, p))
                                    continue

            # Normal satırlar için (link içermeyen saf satırlar)
            if ":" in line and "://" not in line:
                parts = line.split(":", 1)
                u = parts[0].strip().strip('"\'{},[]<>')
                p = parts[1].strip().strip('"\'{},[]<>')
                if len(u) > 1 and len(p) > 0 and u.lower() not in blacklist and len(u.split()) < 3:
                    combos.append((u, p))

        return list(dict.fromkeys(combos))

# ================= THREAD: TEKLİ ÇEKİM =================
class FetchWorker(QThread):
    status_sig = pyqtSignal(str)
    result_sig = pyqtSignal(list, str)
    error_sig = pyqtSignal(str)

    def __init__(self, target):
        super().__init__()
        self.target = target

    def run(self):
        try:
            self.status_sig.emit(f"🌐 Bağlanılıyor: {self.target}...")
            res = requests.get(BASE_API_URL + self.target, timeout=15)
            if res.status_code == 200:
                parsed = LogParser.parse_log(res.text)
                self.result_sig.emit(parsed, res.text)
                self.status_sig.emit(f"✅ Tarama bitti. Ayıklanan combo: {len(parsed)}")
            else:
                self.error_sig.emit(f"HTTP Hatası: {res.status_code}")
        except Exception as e:
            self.error_sig.emit(str(e))

# ================= THREAD: BOT =================
class BotWorker(QThread):
    status_sig = pyqtSignal(str)
    progress_sig = pyqtSignal(int, int)
    done_sig = pyqtSignal(list)

    def __init__(self, targets):
        super().__init__()
        self.targets = targets
        self.results = []

    def fetch(self, target):
        try:
            res = requests.get(BASE_API_URL + target, timeout=15)
            if res.status_code == 200:
                return {"target": target, "combos": LogParser.parse_log(res.text), "ok": True}
        except: pass
        return {"target": target, "ok": False}

    def run(self):
        total = len(self.targets)
        completed = 0
        with ThreadPoolExecutor(max_workers=5) as exec:
            futures = [exec.submit(self.fetch, t) for t in self.targets]
            for f in as_completed(futures):
                res = f.result()
                if res["ok"]: self.results.append(res)
                completed += 1
                self.progress_sig.emit(completed, total)
        self.done_sig.emit(self.results)

# ================= ARAYÜZ =================
class PremiumDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_combos = []
        self.init_ui()
        self.apply_premium_theme()

    def apply_premium_theme(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #0f172a; }
            QWidget { font-family: 'Segoe UI', Arial, sans-serif; color: #f8fafc; }
            QPushButton {
                background-color: #6366f1; color: white; border: none;
                border-radius: 6px; padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #4f46e5; }
            QPushButton:disabled { background-color: #334155; color: #94a3b8; }
            QPushButton#btn_export { background-color: #10b981; }
            QPushButton#btn_export:hover { background-color: #059669; }
            QPushButton#btn_bot { background-color: #ec4899; }
            QPushButton#btn_bot:hover { background-color: #db2777; }
            QLineEdit, QTextEdit {
                background-color: #1e293b; border: 1px solid #334155;
                border-radius: 6px; padding: 10px; color: #f8fafc; font-size: 13px;
            }
            QLineEdit:focus, QTextEdit:focus { border: 1px solid #6366f1; }
            QTableWidget {
                background-color: #1e293b; border: none; border-radius: 8px;
                gridline-color: #334155; color: #f8fafc; font-size: 13px;
            }
            QTableWidget::item:selected { background-color: #312e81; }
            QHeaderView::section {
                background-color: #0f172a; color: #94a3b8; padding: 8px;
                border: none; border-bottom: 2px solid #334155; font-weight: bold; text-align: left;
            }
            QTabWidget::pane { border: 1px solid #334155; border-radius: 8px; background-color: #1e293b; }
            QTabBar::tab {
                background-color: #0f172a; color: #94a3b8; padding: 10px 20px;
                border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px;
            }
            QTabBar::tab:selected { background-color: #1e293b; color: #6366f1; font-weight: bold; border-bottom: 2px solid #6366f1;}
            QProgressBar { background-color: #1e293b; border: 1px solid #334155; border-radius: 4px; text-align: center; color: white; }
            QProgressBar::chunk { background-color: #ec4899; border-radius: 3px; }
            QStatusBar { background-color: #0f172a; color: #94a3b8; border-top: 1px solid #334155; }
        """)

    def init_ui(self):
        self.setWindowTitle("DEVILDEV VIP - Link İçi Combo Extractor")
        self.setMinimumSize(1000, 700)
        
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout(main_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(20)

        top_bar = QHBoxLayout()
        logo = QLabel("🔥 DEVILDEV VIP COMBO")
        logo.setStyleSheet("font-size: 22px; font-weight: 900; color: #6366f1;")
        
        self.input_target = QLineEdit()
        self.input_target.setPlaceholderText("Hedef site girin (örn: zulaoyun.com)...")
        self.input_target.returnPressed.connect(self.start_single)
        self.input_target.setMinimumWidth(350)
        
        btn_scan = QPushButton("🚀 Saf Comboları Çek")
        btn_scan.setCursor(Qt.PointingHandCursor)
        btn_scan.clicked.connect(self.start_single)
        
        top_bar.addWidget(logo)
        top_bar.addStretch()
        top_bar.addWidget(self.input_target)
        top_bar.addWidget(btn_scan)
        main_layout.addLayout(top_bar)

        stat_card = QFrame()
        stat_card.setStyleSheet("background-color: #1e293b; border-radius: 10px; border-left: 4px solid #6366f1;")
        st_layout = QVBoxLayout(stat_card)
        st_title = QLabel("🔥 TEMİZLENMİŞ TOPLAM HESAP (COMBO)")
        st_title.setStyleSheet("color: #94a3b8; font-weight: bold; font-size: 12px;")
        self.lbl_count = QLabel("0")
        self.lbl_count.setStyleSheet("font-size: 24px; font-weight: bold; color: #f8fafc;")
        st_layout.addWidget(st_title)
        st_layout.addWidget(self.lbl_count)
        main_layout.addWidget(stat_card)

        self.tabs = QTabWidget()
        
        tab_table = QWidget()
        t_layout = QVBoxLayout(tab_table)
        
        self.table_accounts = QTableWidget()
        self.table_accounts.setColumnCount(2)
        self.table_accounts.setHorizontalHeaderLabels(["Kullanıcı Adı", "Şifre"])
        self.table_accounts.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table_accounts.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_accounts.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_accounts.setShowGrid(False)
        self.table_accounts.setAlternatingRowColors(True)
        self.table_accounts.setStyleSheet("alternate-background-color: #0f172a;")
        
        actions = QHBoxLayout()
        btn_copy = QPushButton("📋 Comboları Kopyala (user:pass)")
        btn_copy.clicked.connect(self.copy_combos)
        btn_export = QPushButton("💾 CSV İndir")
        btn_export.setObjectName("btn_export")
        btn_export.clicked.connect(self.export_csv)
        actions.addWidget(btn_copy)
        actions.addStretch()
        actions.addWidget(btn_export)
        
        t_layout.addWidget(self.table_accounts)
        t_layout.addLayout(actions)
        self.tabs.addTab(tab_table, "🔑 Saf Combolar")

        tab_debug = QWidget()
        d_layout = QVBoxLayout(tab_debug)
        d_layout.addWidget(QLabel("📄 API'den Gelen Ham Veri:"))
        self.txt_debug = QTextEdit()
        self.txt_debug.setReadOnly(True)
        d_layout.addWidget(self.txt_debug)
        self.tabs.addTab(tab_debug, "🔍 API Ham Yanıt")

        tab_bot = QWidget()
        b_layout = QVBoxLayout(tab_bot)
        lbl_bot = QLabel("🤖 MULTİ-THREAD BOT")
        lbl_bot.setStyleSheet("font-weight: bold; color: #ec4899;")
        self.txt_bot_targets = QTextEdit()
        self.txt_bot_targets.setPlaceholderText("Alt alta hedef siteleri yazın...")
        self.btn_start_bot = QPushButton("⚡ Toplu Taramayı Başlat")
        self.btn_start_bot.setObjectName("btn_bot")
        self.btn_start_bot.clicked.connect(self.start_bot)
        self.bot_progress = QProgressBar()
        self.bot_progress.hide()
        
        b_layout.addWidget(lbl_bot)
        b_layout.addWidget(self.txt_bot_targets)
        b_layout.addWidget(self.bot_progress)
        b_layout.addWidget(self.btn_start_bot)
        self.tabs.addTab(tab_bot, "🛠️ Bot Motoru")

        main_layout.addWidget(self.tabs)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("⚡ Link içi user:pass ayıklayıcı aktif.")

    def start_single(self):
        target = self.input_target.text().strip()
        if not target: return
        self.input_target.setEnabled(False)
        self.worker = FetchWorker(target)
        self.worker.status_sig.connect(self.status.showMessage)
        self.worker.error_sig.connect(self.on_error)
        self.worker.result_sig.connect(self.populate_ui)
        self.worker.start()

    def on_error(self, msg):
        self.status.showMessage(f"❌ Hata: {msg}")
        QMessageBox.warning(self, "Hata", msg)
        self.input_target.setEnabled(True)

    def populate_ui(self, combos, raw_text):
        self.current_combos = combos
        self.lbl_count.setText(str(len(combos)))
        self.txt_debug.setText(raw_text)
        
        self.table_accounts.setRowCount(0)
        for i, (u, p) in enumerate(combos):
            self.table_accounts.insertRow(i)
            self.table_accounts.setItem(i, 0, QTableWidgetItem(u))
            self.table_accounts.setItem(i, 1, QTableWidgetItem(p))
            
        self.input_target.setEnabled(True)
        self.tabs.setCurrentIndex(0)

    def start_bot(self):
        targets = [t.strip() for t in self.txt_bot_targets.toPlainText().split("\n") if t.strip()]
        if not targets: return
        self.btn_start_bot.setEnabled(False)
        self.bot_progress.setMaximum(len(targets))
        self.bot_progress.setValue(0)
        self.bot_progress.show()
        
        self.b_worker = BotWorker(targets)
        self.b_worker.progress_sig.connect(self.bot_progress.setValue)
        self.b_worker.done_sig.connect(self.on_bot_done)
        self.b_worker.start()

    def on_bot_done(self, results):
        self.btn_start_bot.setEnabled(True)
        self.bot_progress.hide()
        
        folder = "VIP_Saf_Combos_" + datetime.now().strftime("%H-%M-%S")
        os.makedirs(folder, exist_ok=True)
        total = 0
        for res in results:
            t_name = res["target"].replace("://", "_").replace("/", "_")
            total += len(res["combos"])
            with open(os.path.join(folder, f"{t_name}.txt"), "w", encoding="utf-8") as f:
                for u, p in res["combos"]:
                    f.write(f"{u}:{p}\n")
                    
        msg = f"✅ Toplu tarama bitti! Toplam {total} saf combo kaydedildi.\nKlasör: {folder}"
        self.status.showMessage(msg)
        QMessageBox.information(self, "Rapor", msg)

    def copy_combos(self):
        if not self.current_combos: return
        text = "\n".join([f"{u}:{p}" for u, p in self.current_combos])
        QApplication.clipboard().setText(text)
        self.status.showMessage("📋 Saf combolar panoya kopyalandı!")

    def export_csv(self):
        if not self.current_combos: return
        path, _ = QFileDialog.getSaveFileName(self, "CSV Kaydet", "Saf_Combos.csv", "CSV Dosyası (*.csv)")
        if not path: return
        try:
            with open(path, "w", newline='', encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Kullanıcı Adı", "Şifre"])
                writer.writerows(self.current_combos)
            self.status.showMessage(f"💾 Kaydedildi: {path}")
        except Exception as e:
            QMessageBox.critical(self, "Hata", str(e))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = PremiumDashboard()
    window.show()
    sys.exit(app.exec_())
