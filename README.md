Gold (XAU/USD) Automated Technical Scanner & Notification System

Türkçe açıklama aşağıdadır
An automated market scanner built with Python and GitHub Actions that analyzes XAU/USD (Spot Gold) and DXY (US Dollar Index) data, validates setups using an LLM filter, and delivers real-time alerts via Telegram.

Features

• Multi-Timeframe Technical Analysis: Automated calculation of EMA20, EMA50, RSI, ADX, and ATR indicators across 1H and 15M timeframes.
• Correlation Filtering: Cross-validation with DXY (US Dollar Index) trend direction.
• AI (LLM) Confirmation Layer: Secondary validation of mathematical trade setups via LLM API (Gemini / local Ollama).
• Cloud & Local Execution: Serverless automation powered by GitHub Actions alongside a standalone local script.
• Automated Risk Management: Dynamic ATR-based Stop-Loss, Break-Even (1:1), and Take-Profit (1:2) level calculation.

Tech Stack

• Language: Python 3.11
• Libraries: pandas, numpy, yfinance, requests, pytz
• Automation & APIs: GitHub Actions, Telegram Bot API, LLM API

Altın (XAU/USD) Otomatik Teknik Tarama ve Bildirim Sistemi

Python ve GitHub Actions kullanılarak geliştirilmiş; XAU/USD (Ons Altın) ve DXY (Dolar Endeksi) verilerini otomatik olarak analiz eden, belirlenen teknik kriterler oluştuğunda yapay zeka onayı ile Telegram üzerinden anlık bildirim gönderen otomasyon projesidir.

Özellikler

• Çoklu Zaman Dilimi Analizi: 1 saatlik (1H) ve 15 dakikalık (15M) grafiklerde EMA20, EMA50, RSI, ADX ve ATR indikatörlerinin otomatik hesaplanması.
• Korelasyon Kontrolü: DXY (Dolar Endeksi) trend yönü ile çapraz doğrulama.
• Yapay Zeka (LLM) Filtresi: Matematiksel sinyallerin LLM API (Gemini / yerel Ollama) üzerinden ikinci bir doğrulamadan geçirilmesi.
• Bulut ve Yerel Çalışma Desteği: GitHub Actions üzerinden sunucusuz (serverless) otomasyon ve yerel çalışma seçeneği.
• Risk Yönetimi: ATR tabanlı dinamik Stop-Loss, Başabaş (1:1) ve Kar Al (1:2) seviyelerinin otomatik hesaplanması.

Kullanılan Teknolojiler

• Dil: Python 3.11
• Kütüphaneler: pandas, numpy, yfinance, requests, pytz
• Otomasyon & Entegrasyon: GitHub Actions, Telegram Bot API, LLM API
