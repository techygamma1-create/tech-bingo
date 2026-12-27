
import os
import uuid
import random
import threading
import io

import qrcode
from flask import Flask, request, jsonify, render_template_string, session, redirect

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "tech-bingo-development-key")

TEACHER_PIN = os.environ.get("TEACHER_PIN", "2468")
lock = threading.RLock()

# 25 possible Bingo answers
CLUES = {
    "CPU": "The brain of a computer that processes instructions.",
    "RAM": "Temporary memory used by running programs.",
    "ROM": "Memory that retains its contents without power.",
    "MONITOR": "An output device that displays information.",
    "KEYBOARD": "An input device used to type text.",
    "MOUSE": "A pointing device used to control the cursor.",
    "PRINTER": "An output device that produces paper copies.",
    "SCANNER": "An input device that converts paper into digital form.",
    "INTERNET": "A worldwide network connecting computers.",
    "BROWSER": "Software used to visit websites.",
    "EMAIL": "Electronic messages sent over the internet.",
    "PASSWORD": "A secret combination used to protect an account.",
    "SOFTWARE": "Programs and instructions that run on a computer.",
    "HARDWARE": "The physical parts of a computer.",
    "DATABASE": "An organized collection of information.",
    "SERVER": "A computer that provides services to other computers.",
    "NETWORK": "A group of connected computers and devices.",
    "ROUTER": "A device that directs data between networks.",
    "USB": "A common connection standard for computer devices.",
    "BINARY": "A number system that uses only 0 and 1.",
    "ALGORITHM": "A step-by-step procedure for solving a problem.",
    "PYTHON": "A popular programming language.",
    "HTML": "The markup language used to structure web pages.",
    "AI": "Technology that enables machines to perform intelligent tasks.",
    "CLOUD": "Internet-based storage and computing services."
}

WORDS = list(CLUES.keys())

players = {}

game = {
    "active": False,
    "paused": False,
    "clue_index": -1,
    "clue_order": [],
    "winner": None,
    "pending_claim": None
}


def new_card():
    """Create a shuffled 5 x 5 card with a free centre."""
    card = random.sample(WORDS, 24)
    card.insert(12, "FREE")
    return card


def has_bingo(marks):
    """Check rows, columns and diagonals."""
    marked = set(marks)
    marked.add(12)

    lines = []

    for row in range(5):
        lines.append([row * 5 + col for col in range(5)])

    for col in range(5):
        lines.append([row * 5 + col for row in range(5)])

    lines.append([0, 6, 12, 18, 24])
    lines.append([4, 8, 12, 16, 20])

    return any(all(cell in marked for cell in line) for line in lines)


def get_clue():
    index = game["clue_index"]

    if index < 0 or index >= len(game["clue_order"]):
        return None

    answer = game["clue_order"][index]

    return {
        "number": index + 1,
        "total": len(game["clue_order"]),
        "question": CLUES[answer]
    }


def teacher_required(function):
    from functools import wraps

    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("is_teacher"):
            return jsonify({"error": "Teacher login required."}), 401
        return function(*args, **kwargs)

    return wrapper


# ---------------- STUDENT PAGE ----------------

STUDENT_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tech Bingo</title>
<style>
* { box-sizing: border-box; }
body {
    font-family: Arial, sans-serif;
    background: #101827;
    color: white;
    text-align: center;
    padding: 12px;
    margin: 0;
}
h1 { color: #55d6be; }
input, button {
    padding: 12px;
    font-size: 16px;
    border: none;
    border-radius: 8px;
    margin: 5px;
}
input { width: 85%; max-width: 320px; }
button { background: #55d6be; font-weight: bold; }
#grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 5px;
    max-width: 520px;
    margin: 15px auto;
}
.cell {
    min-width: 0;
    min-height: 60px;
    padding: 3px;
    background: #26364e;
    color: white;
    border-radius: 7px;
    font-size: clamp(10px, 2.8vw, 14px);
    font-weight: bold;
    overflow-wrap: anywhere;
}
.cell.marked { background: #168b62; }
.cell.free { background: #b88722; }
#clue {
    background: #26364e;
    padding: 16px;
    border-radius: 12px;
    max-width: 520px;
    margin: 12px auto;
}
#status { color: #55d6be; font-weight: bold; }
#bingoButton {
    background: #f2b83f;
    color: #161616;
    font-size: 20px;
    padding: 16px 30px;
}
.small { color: #b8c5d8; font-size: 13px; }
</style>
</head>
<body>

<h1>TECH BINGO</h1>
<p id="playerCount">Connecting...</p>

<div id="joinBox">
    <h3>Join the classroom game</h3>
    <input id="playerName" maxlength="25" placeholder="Enter your name">
    <br>
    <button onclick="joinGame()">JOIN GAME</button>
</div>

<div id="gameArea" style="display:none">
    <h3 id="welcome"></h3>

    <div id="clue">
        <h3 id="clueTitle">Waiting for teacher...</h3>
        <p id="clueText">Your game will begin shortly.</p>
    </div>

    <p id="status">Listen to your teacher.</p>
    <div id="grid"></div>

    <button id="bingoButton" onclick="claimBingo()">BINGO!</button>
    <p class="small">Tap the matching word for each clue. The centre FREE square is already marked.</p>
</div>

<script>
let playerId = localStorage.getItem("techBingoPlayer");

if (!playerId) {
    playerId = (crypto.randomUUID
        ? crypto.randomUUID()
        : String(Date.now()) + Math.random());

    localStorage.setItem("techBingoPlayer", playerId);
}

let myCard = [];
let myMarks = [];
let joined = false;
let lastClue = -1;

async function joinGame() {
    const name = document.getElementById("playerName").value.trim();

    if (!name) {
        alert("Please enter your name.");
        return;
    }

    const response = await fetch("/api/join", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({name: name, player_id: playerId})
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.error || "Could not join.");
        return;
    }

    joined = true;
    document.getElementById("joinBox").style.display = "none";
    document.getElementById("gameArea").style.display = "block";
    document.getElementById("welcome").innerText = "Player: " + data.name;

    update();
}

async function markCell(index) {
    if (!joined) return;

    const response = await fetch("/api/mark", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            player_id: playerId,
            cell_index: index
        })
    });

    const data = await response.json();
    document.getElementById("status").innerText =
        data.message || "Please try again.";

    await update();
}

async function claimBingo() {
    const response = await fetch("/api/claim", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({player_id: playerId})
    });

    const data = await response.json();
    document.getElementById("status").innerText =
        data.message || "Could not submit Bingo claim.";

    await update();
}

function drawGrid() {
    const grid = document.getElementById("grid");
    grid.innerHTML = "";

    myCard.forEach((word, index) => {
        const cell = document.createElement("button");
        cell.className = "cell";
        cell.innerText = word;

        if (word === "FREE") cell.classList.add("free");
        if (myMarks.includes(index) || word === "FREE") {
            cell.classList.add("marked");
        }

        cell.onclick = () => markCell(index);
        grid.appendChild(cell);
    });
}

async function update() {
    try {
        const response = await fetch(
            "/api/state?player_id=" + encodeURIComponent(playerId)
        );

        const data = await response.json();

        if (!data.joined) return;

        joined = true;
        myCard = data.card;
        myMarks = data.marks;

        document.getElementById("joinBox").style.display = "none";
        document.getElementById("gameArea").style.display = "block";
        document.getElementById("welcome").innerText = "Player: " + data.name;

        document.getElementById("playerCount").innerText =
            "Players joined: " + data.player_count;

        if (data.clue) {
            document.getElementById("clueTitle").innerText =
                "CLUE " + data.clue.number + " / " + data.clue.total;
            document.getElementById("clueText").innerText =
                data.clue.question;
        } else {
            document.getElementById("clueTitle").innerText =
                data.active ? "Game in progress" : "Waiting for teacher";
            document.getElementById("clueText").innerText =
                "Listen to your teacher.";
        }

        if (data.winner) {
            document.getElementById("status").innerText =
                "🏆 Winner: " + data.winner;
        } else if (data.pending_claim) {
            document.getElementById("status").innerText =
                "Bingo claim submitted! Waiting for teacher verification.";
        } else if (data.paused) {
            document.getElementById("status").innerText =
                "Game paused. Please wait.";
        } else if (data.clue_index !== lastClue) {
            lastClue = data.clue_index;
            document.getElementById("status").innerText =
                data.active ? "Find the matching word!" : "Waiting for teacher.";
        }

        document.getElementById("bingoButton").disabled =
            !data.active || data.paused || !!data.winner;

        drawGrid();

    } catch (error) {
        document.getElementById("status").innerText =
            "Connection interrupted. Reconnecting...";
    }
}

setInterval(() => {
    if (joined) update();
}, 2000);
</script>
</body>
</html>
"""


# ---------------- TEACHER PAGE ----------------

TEACHER_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tech Bingo Teacher</title>
<style>
body {
    font-family: Arial, sans-serif;
    background: #101827;
    color: white;
    padding: 18px;
    text-align: center;
}
h1 { color: #55d6be; }
.panel {
    background: #26364e;
    border-radius: 12px;
    padding: 18px;
    margin: 14px auto;
    max-width: 850px;
}
button, input {
    padding: 13px 18px;
    margin: 6px;
    border: none;
    border-radius: 8px;
    font-size: 16px;
}
button { background: #55d6be; font-weight: bold; cursor: pointer; }
input { max-width: 250px; }
#qr { width: 210px; background: white; padding: 10px; }
#clue { font-size: clamp(22px, 4vw, 38px); }
#players { line-height: 1.8; }
#pending { color: #ffc857; font-size: 22px; font-weight: bold; }
</style>
</head>
<body>

<h1>TECH BINGO — TEACHER CONTROL</h1>

<div id="login" class="panel">
    <h2>Teacher Login</h2>
    <input id="pin" type="password" placeholder="Teacher PIN">
    <br>
    <button onclick="loginTeacher()">LOGIN</button>
    <p id="loginMessage"></p>
</div>

<div id="dashboard" style="display:none">

    <div class="panel">
        <h2>Student QR Code</h2>
        <img id="qr" src="/qr.png">
        <p>Students scan this QR code using their own mobile internet.</p>
        <h3 id="studentLink"></h3>
        <h2>Players joined: <span id="count">0</span></h2>
    </div>

    <div class="panel">
        <h2 id="clueNumber">Game not started</h2>
        <p id="clue">Waiting for students...</p>
        <button onclick="action('start')">START NEW GAME</button>
        <button onclick="action('next')">NEXT CLUE</button>
        <button onclick="action('pause')">PAUSE / RESUME</button>
        <button onclick="action('reset')">RESET GAME</button>
    </div>

    <div class="panel">
        <h2>First Bingo Claim</h2>
        <p id="pending">No claim yet</p>
        <button onclick="action('approve')">VERIFY & CONFIRM WINNER</button>
        <button onclick="action('reject')">REJECT CLAIM</button>
    </div>

    <div class="panel">
        <h2>Winner</h2>
        <h1 id="winner">Not yet declared</h1>
    </div>

    <div class="panel">
        <h2>Live Players</h2>
        <div id="players">No players yet.</div>
    </div>
</div>

<script>
let loggedIn = false;

async function loginTeacher() {
    const pin = document.getElementById("pin").value;

    const response = await fetch("/api/teacher/login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({pin: pin})
    });

    const data = await response.json();

    if (!response.ok) {
        document.getElementById("loginMessage").innerText =
            data.error || "Login failed.";
        return;
    }

    loggedIn = true;
    document.getElementById("login").style.display = "none";
    document.getElementById("dashboard").style.display = "block";
    refresh();
}

async function action(name) {
    const response = await fetch("/api/teacher/action", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: name})
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.error || "Action failed.");
        return;
    }

    if (data.message) alert(data.message);
    refresh();
}

function escapeHtml(value) {
    const div = document.createElement("div");
    div.innerText = value;
    return div.innerHTML;
}

async function refresh() {
    if (!loggedIn) return;

    const response = await fetch("/api/teacher/state");

    if (response.status === 401) {
        loggedIn = false;
        document.getElementById("dashboard").style.display = "none";
        document.getElementById("login").style.display = "block";
        return;
    }

    const data = await response.json();

    document.getElementById("count").innerText = data.player_count;

    if (data.clue) {
        document.getElementById("clueNumber").innerText =
            "CLUE " + data.clue.number + " / " + data.clue.total;
        document.getElementById("clue").innerText =
            data.clue.question;
    } else {
        document.getElementById("clueNumber").innerText =
            data.active ? "Game in progress" : "Game not started";
        document.getElementById("clue").innerText =
            "Waiting for next clue...";
    }

    document.getElementById("winner").innerText =
        data.winner || "Not yet declared";

    document.getElementById("pending").innerText =
        data.pending_claim
        ? "BINGO CLAIM: " + data.pending_claim.name
        : "No claim yet";

    document.getElementById("players").innerHTML =
        data.players.length
        ? data.players.map((p, i) =>
            (i + 1) + ". " + escapeHtml(p.name) +
            (p.winner ? " 🏆 WINNER" : "") + "<br>"
          ).join("")
        : "No players yet.";
}

document.getElementById("studentLink").innerText = location.origin;

setInterval(refresh, 2000);
</script>
</body>
</html>
"""


# ---------------- PAGES ----------------

@app.route("/")
def home():
    return render_template_string(STUDENT_HTML)


@app.route("/teacher")
def teacher():
    return render_template_string(TEACHER_HTML)


@app.route("/qr.png")
def qr_image():
    # Use the public address that the student opened.
    public_url = request.url_root
    img = qrcode.make(public_url)
    output = io.BytesIO()
    img.save(output, format="PNG")
    output.seek(0)

    from flask import send_file
    return send_file(output, mimetype="image/png")


# ---------------- STUDENT API ----------------

@app.route("/api/join", methods=["POST"])
def join():
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()[:25]
    player_id = str(data.get("player_id", ""))[:100]

    if not name or not player_id:
        return jsonify({"error": "Enter your name and try again."}), 400

    with lock:
        if player_id not in players:
            players[player_id] = {
                "name": name,
                "card": new_card(),
                "marks": [],
                "winner": False
            }
        else:
            players[player_id]["name"] = name

        return jsonify({"name": players[player_id]["name"]})


@app.route("/api/state")
def player_state():
    player_id = request.args.get("player_id", "")

    with lock:
        player = players.get(player_id)

        if not player:
            return jsonify({"joined": False})

        return jsonify({
            "joined": True,
            "name": player["name"],
            "card": player["card"],
            "marks": player["marks"],
            "active": game["active"],
            "paused": game["paused"],
            "clue_index": game["clue_index"],
            "clue": get_clue(),
            "winner": game["winner"],
            "pending_claim": bool(game["pending_claim"]),
            "player_count": len(players)
        })


@app.route("/api/mark", methods=["POST"])
def mark():
    data = request.get_json(silent=True) or {}
    player_id = str(data.get("player_id", ""))

    try:
        cell_index = int(data.get("cell_index", -1))
    except (TypeError, ValueError):
        return jsonify({"message": "Invalid cell."}), 400

    with lock:
        player = players.get(player_id)

        if not player:
            return jsonify({"message": "Join the game first."}), 403

        if not game["active"] or game["paused"] or game["winner"] or game["pending_claim"]:
            return jsonify({"message": "Wait for the next clue."})

        if cell_index < 0 or cell_index >= 25:
            return jsonify({"message": "Invalid cell."}), 400

        answer = game["clue_order"][game["clue_index"]]

        if player["card"][cell_index] != answer:
            return jsonify({"message": "Incorrect! Find the matching word."})

        if cell_index in player["marks"]:
            return jsonify({"message": "Already marked!"})

        player["marks"].append(cell_index)

        if has_bingo(player["marks"]):
            return jsonify({"message": "You have a Bingo line! Shout BINGO and submit your claim!"})

        return jsonify({"message": "Correct answer! Cell marked."})


@app.route("/api/claim", methods=["POST"])
def claim():
    data = request.get_json(silent=True) or {}
    player_id = str(data.get("player_id", ""))

    with lock:
        player = players.get(player_id)

        if not player:
            return jsonify({"message": "Player not found."}), 403

        if game["winner"]:
            return jsonify({"message": "A winner has already been confirmed."})

        if game["pending_claim"]:
            return jsonify({"message": "A claim is already being checked."})

        if not game["active"] or not has_bingo(player["marks"]):
            return jsonify({"message": "No valid Bingo line yet."})

        game["pending_claim"] = {
            "player_id": player_id,
            "name": player["name"]
        }
        game["paused"] = True

        return jsonify({"message": "Bingo claim submitted! Wait for teacher verification."})


# ---------------- TEACHER API ----------------

@app.route("/api/teacher/login", methods=["POST"])
def teacher_login():
    data = request.get_json(silent=True) or {}

    if str(data.get("pin", "")) != TEACHER_PIN:
        return jsonify({"error": "Incorrect teacher PIN."}), 401

    session["is_teacher"] = True
    return jsonify({"message": "Teacher login successful."})


@app.route("/api/teacher/state")
@teacher_required
def teacher_state():
    with lock:
        return jsonify({
            "active": game["active"],
            "paused": game["paused"],
            "clue": get_clue(),
            "player_count": len(players),
            "winner": game["winner"],
            "pending_claim": game["pending_claim"],
            "players": [
                {"name": p["name"], "winner": p["winner"]}
                for p in players.values()
            ]
        })


@app.route("/api/teacher/action", methods=["POST"])
@teacher_required
def teacher_action():
    data = request.get_json(silent=True) or {}
    action = data.get("action")

    with lock:
        if action == "start":
            game["clue_order"] = random.sample(WORDS, len(WORDS))
            game["clue_index"] = 0
            game["active"] = True
            game["paused"] = False
            game["winner"] = None
            game["pending_claim"] = None

            for player in players.values():
                player["card"] = new_card()
                player["marks"] = []
                player["winner"] = False

            return jsonify({"message": "New game started! All cards randomized."})

        if action == "next":
            if not game["active"]:
                return jsonify({"message": "Start the game first."})

            if game["paused"]:
                return jsonify({"message": "Resume the game first."})

            if game["clue_index"] >= len(game["clue_order"]) - 1:
                game["active"] = False
                return jsonify({"message": "All clues have been announced."})

            game["clue_index"] += 1
            return jsonify({"message": "Next clue displayed."})

        if action == "pause":
            if not game["active"]:
                return jsonify({"message": "No active game."})

            game["paused"] = not game["paused"]
            message = "Game paused." if game["paused"] else "Game resumed."
            return jsonify({"message": message})

        if action == "approve":
            pending = game["pending_claim"]

            if not pending:
                return jsonify({"message": "There is no Bingo claim to verify."})

            player = players.get(pending["player_id"])

            if not player or not has_bingo(player["marks"]):
                return jsonify({"message": "Bingo verification failed."})

            player["winner"] = True
            game["winner"] = player["name"]
            game["active"] = False
            game["paused"] = True
            game["pending_claim"] = None

            return jsonify({"message": "Winner confirmed: " + player["name"]})

        if action == "reject":
            if not game["pending_claim"]:
                return jsonify({"message": "There is no claim to reject."})

            game["pending_claim"] = None
            game["paused"] = False

            return jsonify({"message": "Claim rejected. Game resumed."})

        if action == "reset":
            game["active"] = False
            game["paused"] = False
            game["clue_index"] = -1
            game["clue_order"] = []
            game["winner"] = None
            game["pending_claim"] = None

            for player in players.values():
                player["card"] = new_card()
                player["marks"] = []
                player["winner"] = False

            return jsonify({"message": "Game reset. Players can remain connected."})

        return jsonify({"error": "Unknown action."}), 400


# ---------------- SERVER START ----------------

if __name__ == "__main__":
    print("TECH BINGO SERVER STARTING")
    print("Teacher: http://127.0.0.1:5000/teacher")
    print("Students: http://127.0.0.1:5000/")
    app.run(host="0.0.0.0", port=5000, threaded=True)

