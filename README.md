# Study Desk

**Download: https://akylbek10.github.io/studydesk**

A free study tracker for INTO foundation students, on your own Mac or Windows laptop. It downloads your course files from your centre's IntoStudy (and OneDrive and Outlook), reads your timetable, class news and homework from Compass, lays out your programme week by week (topics, assessments, exams, breaks), and gives every topic an AI tutor, lessons, tests and revision notes. You connect your own AI: free Gemini with a Google account, or your Claude, ChatGPT or Kimi subscription, or an API key.

## Install on a Mac (Intel or Apple silicon, macOS 12 or newer)

1. **Download** `Study-Desk-….zip` (without "windows") from [the latest release](https://github.com/akylbek10/studydesk/releases/latest) and double-click it. Drag **Study Desk** into **Applications**.
2. **Open** Study Desk. The first time, macOS stops it because it isn't from the App Store: click **Done**, open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**, then confirm. Only once.

   ![Click Done, then System Settings → Privacy & Security → Open Anyway](docs/open-anyway.svg)

## Install on Windows (Windows 10 or 11)

1. **Download** `Study-Desk-…-windows.zip` from [the latest release](https://github.com/akylbek10/studydesk/releases/latest). Right-click it → **Extract All…**
2. In the extracted folder, double-click **Study Desk** (`Study Desk.cmd`). If Windows says "Windows protected your PC", click **More info → Run anyway** (Study Desk isn't signed by a paid certificate). A window shows the setup; it closes by itself.
3. Later, open Study Desk from the **Start menu**. It also starts by itself when you sign in to Windows.

## Then, on both

**Follow the guide.** The first start takes a few minutes (Study Desk installs what it needs), then the setup guide opens in your browser: your name and INTO centre, the AI engine, IntoStudy, Compass, and your programme. You sign in to each service yourself; Study Desk never sees your passwords.

You need: internet, your university Microsoft account, and Google Chrome. Compass only lets real browsers in, so Study Desk reads it through a small helper extension in your own Chrome (turn on Developer mode in Chrome and drag one folder in; the guide opens both for you). Without Chrome you can add your timetable from a screenshot.

**Updates:** Settings → Check for updates. Your data stays where it is.
**Your data** lives only on your computer: `~/Library/Application Support/Study Desk` on a Mac, `%LOCALAPPDATA%\Study Desk` on Windows. AI requests go to the AI you connect.
**Uninstall:** Settings → Remove Study Desk (tick the box to delete your data too). On a Mac, then drag the app to the Bin.
**Sharing without GitHub:** `./build.sh` makes both zips in `study-app/dist`; each holds a *How to install.txt*. Send them any way you like.

---

## По-русски

- **Mac:** скачай `Study-Desk-….zip` (без «windows») из [последнего релиза](https://github.com/akylbek10/studydesk/releases/latest), открой и перетащи **Study Desk** в **Программы**. В первый раз macOS не даст открыть: **Готово** → **Системные настройки → Конфиденциальность и безопасность** → **Всё равно открыть**. Это один раз.
- **Windows:** скачай `Study-Desk-…-windows.zip`, правой кнопкой → **Извлечь все…**, в папке дважды нажми **Study Desk**. Если появится «Windows защитил ваш компьютер» → **Подробнее** → **Выполнить в любом случае**. Потом Study Desk открывается из меню «Пуск» и сам запускается при входе в Windows.
- Первый запуск занимает несколько минут, потом в браузере откроется помощник: имя и твой центр INTO, ИИ, IntoStudy, Compass и программа. Входишь везде сам, пароли Study Desk не видит. Для Compass нужен Google Chrome.

Running from source (developers): `cd study-app && uv run python server.py`, then open http://127.0.0.1:8890. Build both zips with `study-app/macapp/build.sh && study-app/winapp/build.sh`; publish with `./release.sh <version> "notes"`.
