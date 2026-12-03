# 📱 SpecInfo PhoneWipe — Instrukcja Instalacji, Obsługi i Druku Zebra 50×25 mm (Windows & Linux)

> **Wersja:** 1.1 (Open Source • MIT • 100% Offline)  
> **Polityka prawna:** Wyłącznie autoryzowana diagnostyka i legalne kasowanie danych (Cryptographic Erase / Clean IPSW Restore). **Zero omijania blokad (zero FRP / Knox / Find My / MDM bypass).**

---

## 1. Co trzeba zainstalować na Windows 10 / 11

Program został zaprojektowany tak, aby **nie wymagał żadnych zewnętrznych paczek `pip`** (działa wyłącznie na wbudowanej bibliotece standardowej Pythona 3).

### ⚡ Opcja 0 (NAJSZYBSZA): Paczka Portable Zero-Install (`SpecInfo-PhoneWipe.exe`)
Jeśli korzystasz z gotowej paczki **`release/SpecInfo-PhoneWipe-Windows-Portable-v1.1.zip`**:
1. **NIE instalujesz Pythona ani nie pobierasz ADB** — oficjalny przenośny Python 3.12 (`runtime/`) oraz oficjalne `adb.exe` / `fastboot.exe` (`bin/platform-tools/`) są już w środku.
2. Wypakuj plik ZIP w dowolne miejsce (np. `C:\SpecInfo-PhoneWipe\`).
3. Kliknij dwukrotnie **`SpecInfo-PhoneWipe.exe`** — aplikacja otwiera się od razu jako **czyste, samodzielne okno programu** (przez Edge/Chrome `--app`, bez czarnego okna konsoli w tle).
4. W górnym pasku masz przycisk **`v1.1.0 • Check Updates`** (sprawdza nowe wersje na `GitHub Releases`, pozwala opcjonalnie zaznaczyć sprawdzanie przy starcie oraz 1 kliknięciem zaktualizować oficjalne `ADB/Fastboot` od Google).
5. Zamykasz aplikację przyciskiem **`⏻ Quit`** w prawym górnym rogu.

---

### Poziom A — Minimum (uruchomienie ze źródeł, Demo Lab i drukarka Zebra)
1. **Python 3.10+** ze strony [python.org/downloads/windows](https://www.python.org/downloads/windows/).
   * **KLUCZOWE:** na pierwszym ekranie instalatora zaznacz na samym dole **`[✓] Add python.exe to PATH`** i kliknij *Install Now*.
2. **Sterownik Twojej drukarki Zebra** w Windowsie (np. *ZDesigner ZD421 / GK420d / ZD220*) zainstalowany normalnie w *Ustawienia → Drukarki i skanery* (dotyczy trybu USB; przy druku sieciowym LAN `9100` nie potrzebujesz nawet sterownika).

### Poziom B — Fizyczne telefony z Androidem po USB-C
1. Pobierz oficjalne narzędzia Google `adb.exe` i `fastboot.exe` jednym poleceniem w folderze `phone-wipe`:
   ```bat
   python scripts\fetch_platform_tools.py
   ```
   Pliki trafią automatycznie do `.\bin\platform-tools\`.
2. **Sterownik USB producenta** (jeśli Windows Update nie dociągnie go sam):
   * dla Samsunga: oficjalny *Samsung Android USB Driver*,
   * dla Pixela / Fastboota: oficjalny *Google USB Driver*.
3. Na telefonie (jeśli ma uruchamiać się normalnie po ADB): włącz *Opcje programisty → Debugowanie USB* i po wpięciu kabla zaakceptuj okienko *Zezwalaj na debugowanie USB*.

### Poziom C — Fizyczne iPhone'y / iPady (USB-C / Lightning)
1. Zainstaluj z Microsoft Store oficjalną aplikację **Apple Devices** *(lub klasyczny **iTunes** ze strony Apple)* — wgrywa do Windowsa wymagany sterownik Apple Mobile Device USB Driver.
2. Zainstaluj paczkę **`libimobiledevice`** dla Windows (`idevice_id.exe`, `ideviceinfo.exe`, `idevicerestore.exe`) i dodaj jej folder do zmiennej `PATH` w systemie Windows.

---

## 2. Co ustawić w telefonie po podpięciu kabla (gdy widać `OFFLINE / CHARGING`)

Domyślnie każdy smartfon po podpięciu USB-C wchodzi w tryb samego ładowania ze względów bezpieczeństwa. Jeśli podpinasz fizyczny telefon, najpierw kliknij u góry **`Demo Lab: ON` → `OFF`** (żeby ukryć symulowane porty demonstracyjne), a następnie ustaw w telefonie:

### 🤖 Telefony i tablety z Androidem (Samsung, Pixel, Xiaomi, Motorola, OnePlus)
1. **Tryb połączenia USB:** po wpięciu kabla ściągnij górną belkę powiadomień → kliknij powiadomienie *Ładowanie urządzenia przez USB* → przełącz z *Tylko ładowanie* na **Przesyłanie plików / Android Auto (MTP)**.
2. **Włączenie Debugowania USB (wymagane do pełnego odczytu IMEI, GB, baterii i wipe'u z kliknięcia):**
   * Wejdź w **Ustawienia → Informacje o telefonie** *(w Samsungu jeszcze: **Informacje o oprogramowaniu**)*.
   * Stuknij **7 razy szybko w „Numer wersji” / „Numer kompilacji”** (podaj PIN ekranu, jeśli zapyta — odblokuje to *Opcje programistyczne*).
   * Cofnij się do **Ustawienia → Opcje programistyczne** *(lub Ustawienia → System → Opcje programistyczne)* i włącz **Debugowanie USB**.
   * **Ważne w nowych Samsungach (One UI 6 / 7 — np. S23, S24, A54, A55):** jeśli przełącznik *Debugowanie USB* jest wyszarzony i nie da się go kliknąć, wejdź w **Ustawienia → Bezpieczeństwo i prywatność → Automatyczna blokada (Auto Blocker)** i ją **wyłącz** (Samsung domyślnie blokuje tam transmisję komend po USB).
   * **Ważne w Xiaomi / Redmi / POCO (MIUI / HyperOS):** w *Opcjach programistycznych* włącz dodatkowo drugi przełącznik niżej: **Debugowanie USB (ustawienia bezpieczeństwa)**.
3. **Autoryzacja klucza RSA na ekranie:** po włączeniu Debugowania USB wyskoczy na telefonie okienko *„Zezwolić na debugowanie USB?”* → zaznacz **`[✓] Zawsze zezwalaj z tego komputera`** i kliknij **Zezwól**. W ciągu 1–2 sekund karta zmieni status z `OFFLINE / CHARGING` na zielone **`READY`**.
4. **Wylogowanie kont przed czyszczeniem (`Wipe`):** w **Ustawienia → Konta** usuń konto **Google** (oraz konto Samsung/Xiaomi). Jeśli konto Google pozostanie aktywne, program celowo zablokuje wipe (`FRP` / `HTTP 403`), chroniąc przed zablokowaniem telefonu po resecie.

### 🍎 iPhone oraz iPad (iOS / iPadOS)
1. Odblokuj ekran po wpięciu kabla, kliknij na komunikacie **„Zaufaj” (Zaufaj temu komputerowi)** i zatwierdź kodem blokady ekranu.
2. *(Jeśli iPhone nie reaguje na kabel po dłuższej blokadzie: w **Ustawienia → Face ID i kod** włącz na dole opcję **Akcesoria**).*
3. Przed czyszczeniem wyloguj **Apple ID / Znajdź (Find My)** w Ustawieniach, aby po czystym wgraniu systemu nie włączyła się blokada *Activation Lock*.

---

## 3. Uruchamianie programu ze źródeł (opcjonalnie)

### Windows 10 / 11
1. Skopiuj cały katalog `phone-wipe/` np. do `C:\SpecInfo-PhoneWipe\`.
2. Kliknij dwukrotnie **`Start-SpecInfo-PhoneWipe.bat`**.
3. Otworzy się okno konsoli serwera, a przeglądarka sama otworzy **`http://127.0.0.1:8765`**.
4. Aby zatrzymać program — zamknij okno konsoli (`Ctrl+C` lub `X`).

### Linux / macOS
```bash
cd phone-wipe
chmod +x start.sh
./start.sh
```

### Dodatkowe flagi uruchomienia (`app.py`)
```bash
python3 app.py --host 127.0.0.1 --port 8765 --no-browser --demo
```
* `--no-browser` — startuje serwer w tle bez automatycznego otwierania karty przeglądarki.
* `--demo` — wymusza włączenie trybu **Demo Lab** przy starcie.

---

## 4. Konfiguracja drukarki Zebra 50×25 mm (5×2.5 cm) i eksport Batch CSV

Kliknij **`🖨️ Zebra 50×25mm`** w górnym pasku aplikacji, aby otworzyć konfigurację:

| Tryb transportu (`Print Transport Mode`) | Kiedy używać | Jak działa pod spodem |
| :--- | :--- | :--- |
| **`Windows Installed Printer (RAW ZPL Spooler)`** | Zebra podpięta po USB do Windowsa | Wysyła surowy kod ZPL (`^XA ... ^XZ`) bezpośrednio przez `winspool.drv` (`RAW`) bez narzutów i błędów skalowania sterownika. |
| **`Network Zebra Printer (TCP Socket Port 9100)`** | Zebra z portem Ethernet / Wi-Fi | Wysyła ZPL wprost na `IP:9100` (działa bez sterowników na Windows i Linux). |
| **`Linux USB (/dev/usb/lp0) or CUPS Raw Queue`** | Zebra na Linuxie | Zapisuje bajty ZPL do `/dev/usb/lp0` lub przez `lp -d <kolejka> -o raw`. |
| **`Browser 50×25mm Preview / Universal System Print`** | Test bez drukarki lub inna drukarka (Brother/Dymo) | Otwiera wektorowy podgląd 1:1 ze skanowalnym **Code 128 + ISO QR Code SVG** i drukuje przez `@page { size: 50mm 25mm; }`. |

* **Zarządzanie partiami (`📦 Batch`) i `📊 Export Batch CSV`:** na pasku nad kartami wpisz nazwę dostawy/palety (np. `PALETA-04` + `Enter`). Klikając **`📊 Export Batch CSV`**, możesz wyeksportować do Excela sam **dzisiejszy dzień**, **wybrany Batch**, **bieżącą sesję**, **zakres dat** lub **pełną historię bez limitu wierszy** (z opcją odfiltrowania rekordów testowych z `Demo Lab`).

### Ważne ustawienia przed drukiem na rolce 50×25 mm:
1. **Rozdzielczość (`Thermal Resolution`):**
   * `203 DPI` (`8 dots/mm`) — generuje ramkę `^PW400 ^LL200` (większość modeli *GK420d, ZD220, ZD420*).
   * `300 DPI` (`12 dots/mm`) — generuje ramkę `^PW600 ^LL300` (modele z głowicą *300 DPI*, np. *ZD421-300dpi*).
2. **Kalibracja nośnika w Windowsie (żeby nie wypluwała pustych naklejek):**
   * W *Właściwości drukarki → Preferencje drukowania* ustaw rozmiar papieru `5.00 cm × 2.50 cm` (`50 × 25 mm`) i przeprowadź jednorazowo fizyczną kalibrację przerw między etykietami (*SmartCalibrate* / przytrzymanie przycisku Feed na Zebrze).
3. **`[✓] Auto-print 50×25 mm sticker immediately after verified wipe`:**
   * Po zaznaczeniu tej opcji Zebra automatycznie drukuje gotową naklejkę natychmiast po zakończeniu procesu czyszczenia i zapisaniu rekordu SHA-256.
4. **Ocena wizualna (`Grade A / B / C`):**
   * Wybierz klasę `A`, `B` lub `C` bezpośrednio na karcie telefonu przed wydrukiem — trafi zarówno na naklejkę `50×25 mm`, jak i do raportu A4 PDF oraz pliku CSV.

---

## 5. Wyłączone i zablokowane PIN-em telefony (Detektor `VID:PID`)

Gdy podepniesz **całkowicie wyłączony** telefon kablem USB-C bez wciskania przycisków, przechodzi on tylko w ładowanie baterii. Moduł `core/usb_detector.py` rozpoznaje jednak surowe identyfikatory **USB `VID:PID`** i wyświetla na karcie dokładną instrukcję dla technika:

| Stan / Tryb telefonu | `VID:PID` | Status na karcie | Co zrobić na stanowisku |
| :--- | :---: | :--- | :--- |
| **Wyłączony / Ładowanie / Ekran z PIN-em (Samsung / Android)** | `04e8:6860` / inne | `OFFLINE / CHARGING` | Włącz telefon i włącz ADB, **albo** wejdź w tryb Recovery/Fastboot bez PIN-u (poniżej). |
| **iPhone / iPad — tryb Recovery** | `05ac:1281` | `RECOVERY_READY` | Wyłącz iPhone'a → przytrzymaj **Przycisk boczny** wpinając kabel USB-C. Kliknij **`Start Recovery Wipe (No PIN)`** (czysty restore `.ipsw`). |
| **iPhone / iPad — tryb DFU** | `05ac:1227` | `RECOVERY_READY` | Tryb DFU wykryty — gotowy do czystego restore `.ipsw` bez PIN-u ekranu. |
| **iPhone — ekran z PIN-em / brak *Zaufaj*** | `05ac:12a8` | `GUIDANCE_NEEDED` | Odblokuj ekran i kliknij *Zaufaj*, **albo** przełącz w *Recovery Mode* przyciskiem bocznym. |
| **Android — Fastboot / Bootloader** (Pixel, Motorola, Xiaomi, OnePlus) | `18d1:4ee0` / `d00d` | `READY` / `RECOVERY_READY` | Wyłącz telefon → przytrzymaj **Vol-** przy wpinaniu USB-C. Uruchom czyszczenie `fastboot -w`. |
| **Samsung — Download / Odin Mode** | `04e8:685d` | `GUIDANCE_NEEDED` | Aby zrobić fabryczny reset bez PIN-u: przytrzymaj **Vol- + Power (7s)** do restartu i od razu trzymaj **Vol+ + Power** (z wpiętym kablem USB-C) → *Wipe data/factory reset*. |

> **Ważne dla iPhone'a w trybie Recovery:** Jeśli przed wyczyszczeniem było włączone *Find My (iCloud)*, po wgraniu czystego iOS system wyświetli ekran *Activation Lock* i wymagane będzie hasło właściciela. Program nie wykonuje żadnych nielegalnych bypassów.

---

## 6. Rozwiązywanie problemów (Troubleshooting)

* **Telefon po wpięciu wisi jako `OFFLINE / CHARGING` mimo włączonego Debugowania USB:**
  * W Samsungach z One UI 6/7 wyłącz *Ustawienia → Bezpieczeństwo i prywatność → Automatyczna blokada (Auto Blocker)*. W Windowsie sprawdź *Menedżer urządzeń (Device Manager)* — jeśli przy `ADB Interface` świeci żółty wykrzyknik, doinstaluj sterownik w *Windows Update → Opcje zaawansowane → Aktualizacje opcjonalne*.

* **Kliknięcie `Start-SpecInfo-PhoneWipe.bat` otwiera Microsoft Store zamiast Pythona:**
  * Zainstaluj Pythona z `python.org` z zaznaczonym `Add python.exe to PATH`, a w Windows *Ustawienia → Aplikacje → Aliasy wykonywania aplikacji* wyłącz fałszywe aliasy `python.exe` / `python3.exe` kierujące do Sklepu Microsoft.
* **Na karcie Androida widać `ADB Unauthorized`:**
  * Sprawdź ekran telefonu — kliknij *Zawsze zezwalaj z tego komputera* → *Zezwól*.
* **Przycisk kasowania zablokowany (`Owner Unlock Required (No Bypass)` / `HTTP 403`):**
  * Na telefonie wykryto aktywne konto Google (ryzyko FRP), blokadę *Find My* albo nadzór firmowy *MDM*. Właściciel musi najpierw wylogować konto / usunąć urządzenie z *Find My* / zwolnić z MDM.
* **Drukarka Zebra nie drukuje na Windowsie:**
  * Upewnij się, że w ustawieniach `🖨️ Zebra 50×25mm` wybrana nazwa drukarki zgadza się co do znaku z nazwą w Windowsie (*Refresh List*). Jeśli drukarka drukuje tekst kodu `^XA ^CI28 ...` zamiast grafiki — wybrany jest sterownik tekstowy zamiast ZPL, albo w trybie USB używasz niewłaściwego sterownika; użyj trybu **`Windows Installed Printer (RAW ZPL Spooler)`** ze sterownikiem *ZDesigner*.
