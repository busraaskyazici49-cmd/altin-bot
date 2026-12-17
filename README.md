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
