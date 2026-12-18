import os
import json
import random
import sqlite3
import time
import urllib.request
from datetime import datetime, UTC
from pathlib import Path

from flask import Flask, jsonify, request, render_template

try:
    import chess
except ImportError:
    chess = None


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "game_master.db"

app = Flask(__name__)


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                category TEXT,
                description TEXT
            );
            CREATE TABLE IF NOT EXISTS game_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                game_id INTEGER,
                difficulty TEXT,
                score INTEGER DEFAULT 0,
                start_time TEXT,
                end_time TEXT,
                correct_answers INTEGER DEFAULT 0,
                incorrect_answers INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                performance TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(game_id) REFERENCES games(id)
            );
            CREATE TABLE IF NOT EXISTS game_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                prompt TEXT,
                answer TEXT,
                feedback TEXT,
                points INTEGER,
                created_at TEXT,
                FOREIGN KEY(session_id) REFERENCES game_sessions(id)
            );
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                points INTEGER,
                reason TEXT,
                created_at TEXT,
                UNIQUE(session_id, reason),
                FOREIGN KEY(session_id) REFERENCES game_sessions(id)
            );
            """
        )
        games = [
            ("Math Ludo", "Board", "Roll, answer questions, and race tokens home."),
            ("Knowledge Snakes and Ladders", "Board", "Climb ladders and avoid snakes by answering correctly."),
            ("Smart Chess Challenge", "Strategy", "Play chess with legal moves and timed puzzles."),
            ("Number Sorting Master", "Puzzle", "Sort numbers and fractions correctly."),
            ("Sudoku Battle", "Puzzle", "Complete a valid Sudoku grid."),
            ("Memory Match", "Memory", "Match cards, terms, and answers."),
            ("2048 Number Merge", "Puzzle", "Merge matching tiles to reach 2048."),
            ("Study Monopoly", "Board", "Buy properties and learn through questions."),
            ("Color Sorting Puzzle", "Puzzle", "Move colored balls into matching containers."),
            ("Spin and Solve", "Quiz", "Spin for a topic and solve questions."),
            ("Puzzle Challenge", "Puzzle", "Solve logic, number, and word puzzles."),
            ("Story Adventure", "Adventure", "Choose paths in an AI-assisted story."),
            ("Quiz Battle", "Quiz", "Race through subject-based quiz rounds."),
            ("Strategy Challenge", "Strategy", "Choose effective responses to strategic scenarios."),
            ("Creative Challenge", "Creative", "Complete writing and imagination challenges."),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO games(name,category,description) VALUES(?,?,?)",
            games,
        )
        conn.execute(
            "INSERT OR IGNORE INTO users(username,email,created_at) VALUES(?,?,?)",
            ("guest", "", datetime.now(UTC).isoformat()),
        )


GAMES = [
    {"id": 1, "name": "Math Ludo", "category": "Board", "icon": "dice", "description": "Race your tokens by solving math questions."},
    {"id": 2, "name": "Knowledge Snakes and Ladders", "category": "Board", "icon": "snake", "description": "Knowledge determines every move."},
    {"id": 3, "name": "Smart Chess Challenge", "category": "Strategy", "icon": "chess", "description": "A chessboard with verified legal moves."},
    {"id": 4, "name": "Number Sorting Master", "category": "Puzzle", "icon": "sort", "description": "Sort values quickly and accurately."},
    {"id": 5, "name": "Sudoku Battle", "category": "Puzzle", "icon": "grid", "description": "Complete a logical 9x9 Sudoku grid."},
    {"id": 6, "name": "Memory Match", "category": "Memory", "icon": "cards", "description": "Match terms and answers."},
    {"id": 7, "name": "2048 Number Merge", "category": "Puzzle", "icon": "merge", "description": "Merge tiles and reach 2048."},
    {"id": 8, "name": "Study Monopoly", "category": "Board", "icon": "bank", "description": "Learn, earn, and build properties."},
    {"id": 9, "name": "Color Sorting Puzzle", "category": "Puzzle", "icon": "colors", "description": "Arrange each ball in its own container."},
    {"id": 10, "name": "Spin and Solve", "category": "Quiz", "icon": "spin", "description": "Spin a topic wheel and answer questions."},
    {"id": 11, "name": "Puzzle Challenge", "category": "Puzzle", "icon": "puzzle", "description": "Solve varied logic and word puzzles."},
    {"id": 12, "name": "Story Adventure", "category": "Adventure", "icon": "story", "description": "Make choices that shape an adventure."},
    {"id": 13, "name": "Quiz Battle", "category": "Quiz", "icon": "quiz", "description": "Fast rounds across four subjects."},
    {"id": 14, "name": "Strategy Challenge", "category": "Strategy", "icon": "strategy", "description": "Evaluate decisions and consequences."},
    {"id": 15, "name": "Creative Challenge", "category": "Creative", "icon": "creative", "description": "Build words and create short stories."},
]


FALLBACK_QUESTIONS = [
    {"prompt": "What is 12 × 8?", "choices": ["96", "88", "108", "112"], "answer": "96", "explanation": "12 × 8 = 96."},
    {"prompt": "Which planet is known as the Red Planet?", "choices": ["Venus", "Mars", "Jupiter", "Mercury"], "answer": "Mars", "explanation": "Mars appears red because of iron oxide on its surface."},
    {"prompt": "What is 3/4 as a decimal?", "choices": ["0.25", "0.34", "0.75", "0.85"], "answer": "0.75", "explanation": "3 divided by 4 is 0.75."},
    {"prompt": "Which data structure uses FIFO order?", "choices": ["Stack", "Queue", "Tree", "Graph"], "answer": "Queue", "explanation": "A queue follows First-In-First-Out."},
]


def gemini_generate(prompt):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt + "\nReturn only valid JSON."}]}],
        "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        endpoint + "?key=" + api_key,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except Exception:
            time.sleep(0.25)
    return None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True})


@app.route("/api/games")
def games():
    return jsonify(GAMES)


@app.route("/api/session/start", methods=["POST"])
def start_session():
    data = request.get_json(silent=True) or {}
    game_name = str(data.get("game", "")).strip()
    difficulty = str(data.get("difficulty", "Beginner")).strip()
    with db() as conn:
        game = conn.execute("SELECT id FROM games WHERE name=?", (game_name,)).fetchone()
        user = conn.execute("SELECT id FROM users WHERE username='guest'").fetchone()
        if not game:
            return jsonify({"error": "Unknown game"}), 400
        cursor = conn.execute(
            "INSERT INTO game_sessions(user_id,game_id,difficulty,start_time,status) VALUES(?,?,?,?,?)",
            (user["id"], game["id"], difficulty, datetime.now(UTC).isoformat(), "active"),
        )
        session_id = cursor.lastrowid
    return jsonify({"sessionId": session_id})


@app.route("/api/session/update", methods=["POST"])
def update_session():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    if not isinstance(session_id, int):
        return jsonify({"error": "Invalid session"}), 400
    allowed = {"score", "correct_answers", "incorrect_answers", "status", "performance"}
    fields = {key: data[key] for key in allowed if key in data}
    if "status" in fields and fields["status"] == "completed":
        fields["end_time"] = datetime.now(UTC).isoformat()
    if not fields:
        return jsonify({"error": "No valid fields"}), 400
    set_clause = ",".join(key + "=?" for key in fields)
    values = list(fields.values()) + [session_id]
    with db() as conn:
        row = conn.execute("SELECT id,status FROM game_sessions WHERE id=?", (session_id,)).fetchone()
        if not row:
            return jsonify({"error": "Session not found"}), 404
        conn.execute("UPDATE game_sessions SET " + set_clause + " WHERE id=?", values)
    return jsonify({"ok": True})


@app.route("/api/question", methods=["POST"])
def question():
    data = request.get_json(silent=True) or {}
    game = str(data.get("game", "Quiz Battle"))
    difficulty = str(data.get("difficulty", "Beginner"))
    prompt = (
        f'Generate one {difficulty.lower()} educational multiple-choice question for {game}. '
        "JSON fields: prompt, choices (4 strings), answer (exact choice), explanation."
    )
    result = gemini_generate(prompt)
    if not isinstance(result, dict) or not all(k in result for k in ("prompt", "choices", "answer", "explanation")):
        result = random.choice(FALLBACK_QUESTIONS)
    if result["answer"] not in result["choices"]:
        result = random.choice(FALLBACK_QUESTIONS)
    return jsonify({
        "prompt": result["prompt"],
        "question": result["prompt"],
        "choices": result["choices"],
        "options": result["choices"],
        "answer": result["answer"],
        "explanation": result["explanation"],
    })


@app.route("/api/answer", methods=["POST"])
def answer():
    data = request.get_json(silent=True) or {}
    answer = str(data.get("answer", "")).strip()
    correct = str(data.get("correctAnswer", "")).strip()
    if not answer or not correct:
        return jsonify({"error": "Answer and correctAnswer are required"}), 400
    is_correct = answer.lower() == correct.lower()
    return jsonify({
        "correct": is_correct,
        "feedback": "Correct! Well done." if is_correct else "Not quite. The answer is " + correct + ".",
    })


@app.route("/api/score", methods=["POST"])
def score():
    data = request.get_json(silent=True) or {}
    session_id = data.get("sessionId")
    points = data.get("points")
    reason = str(data.get("reason", "game action")).strip()
    if not isinstance(session_id, int) or not isinstance(points, int):
        return jsonify({"error": "Invalid score"}), 400
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO scores(session_id,points,reason,created_at) VALUES(?,?,?,?)",
                (session_id, points, reason, datetime.now(UTC).isoformat()),
            )
    except sqlite3.IntegrityError:
        return jsonify({"error": "This score action was already submitted"}), 409
    return jsonify({"ok": True})


@app.route("/api/history")
def history():
    with db() as conn:
        rows = conn.execute(
            """
            SELECT gs.id, g.name, gs.difficulty, gs.score, gs.correct_answers,
                   gs.incorrect_answers, gs.status, gs.start_time, gs.end_time
            FROM game_sessions gs JOIN games g ON g.id=gs.game_id
            ORDER BY gs.id DESC LIMIT 100
            """
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/leaderboard")
def leaderboard():
    with db() as conn:
        rows = conn.execute(
            """
            SELECT g.name, gs.difficulty, gs.score, gs.correct_answers, gs.status
            FROM game_sessions gs JOIN games g ON g.id=gs.game_id
            WHERE gs.status='completed'
            ORDER BY gs.score DESC, gs.correct_answers DESC LIMIT 20
            """
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/chess/state", methods=["POST"])
def chess_state():
    if chess is None:
        return jsonify({"error": "Chess rules library is not installed"}), 503
    data = request.get_json(silent=True) or {}
    fen = data.get("fen")
    move = data.get("move")
    board = chess.Board() if fen in (None, "") else chess.Board(fen)
    if move:
        try:
            parsed = board.parse_uci(move)
        except ValueError:
            return jsonify({"error": "Invalid move format"}), 400
        if parsed not in board.legal_moves:
            return jsonify({"error": "Illegal chess move"}), 400
        board.push(parsed)
    return jsonify({
        "fen": board.fen(),
        "turn": "white" if board.turn == chess.WHITE else "black",
        "check": board.is_check(),
        "checkmate": board.is_checkmate(),
        "draw": board.is_game_over() and not board.is_checkmate(),
        "legalMoves": [move.uci() for move in board.legal_moves],
    })


init_db()


if __name__ == "__main__":
    app.run(debug=True)
