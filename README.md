# Project Game Master

A Flask-based educational gaming dashboard with 15 playable games, SQLite session storage, leaderboard and progress history.

## Start

```powershell
cd "C:\Users\Pranay Kumar\OneDrive\Desktop\project"
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

To use Gemini dynamically, set a key before starting Flask:

```powershell
$env:GEMINI_API_KEY="your-key"
python app.py
```

Without a key or network connection, the app uses validated offline questions.

## Test

```powershell
python -m pip install pytest
python -m pytest -q
```
