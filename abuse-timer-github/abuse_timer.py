# Admin Abuse Timer - change l'icone du jeu meme quand aucun serveur Roblox n'est ouvert.
# Lance par GitHub Actions toutes les 5 minutes. Meme logique que AdminAbuseTimerService (jeu).
# La cle API vient du secret GitHub ROBLOX_API_KEY (jamais dans ce fichier).
import json, os, sys, time, uuid, urllib.request, urllib.error

API_KEY = os.environ.get("ROBLOX_API_KEY", "")
UNIVERSE_ID = "10769971032"
PLACE_ID = "127286455659268"
DATASTORE = "AdminAbuseTimer_v1"
KEY = "State"
ORIGINAL_ICON = "135119980791846"
NOW_TIME = 30 * 60

STAGES = [  # (secondes restantes, nom, asset image)
    (43200, "12hours", "94132318650772"),
    (21600, "6hours", "92566159888673"),
    (18000, "5hours", "102978788981842"),
    (14400, "4hours", "127389167515822"),
    (10800, "3hours", "86037365821661"),
    (7200, "2hours", "127256992160281"),
    (3600, "1hour", "70919942673340"),
    (1800, "30minutes", "135082160607103"),
    (900, "15minutes", "135082160607103"),  # EN ATTENTE : 15minutes.png pas encore importe (image 30 min)
    (0, "now", "90058642009149"),
]
NOW_STAGE = len(STAGES)  # index 1-based comme dans le jeu


def request(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("x-api-key", API_KEY)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def entry_url():
    return (f"https://apis.roblox.com/cloud/v2/universes/{UNIVERSE_ID}"
            f"/data-stores/{DATASTORE}/entries/{KEY}")


def read_state():
    status, text = request("GET", entry_url())
    if status == 404:
        return None
    if status != 200:
        sys.exit(f"Lecture du timer impossible ({status}) : {text[:200]}")
    return json.loads(text).get("value")


def write_state(state):
    body = json.dumps({"value": state}).encode()
    status, text = request("PATCH", entry_url() + "?allowMissing=true", body,
                           {"Content-Type": "application/json"})
    if status >= 300:
        print(f"Ecriture du timer impossible ({status}) : {text[:200]}")


def stage_for(remaining):
    if remaining <= 0:
        return NOW_STAGE
    for i in range(NOW_STAGE - 1, 0, -1):
        if STAGES[i - 1][0] >= remaining:
            return i
    return 1


def advance(state, now):
    state = dict(state)
    if state.get("Status") == "Running":
        remaining = state.get("EndsAt", now) - now
        if remaining <= 0:
            state["Status"] = "Now"
            state["NowUntil"] = state.get("EndsAt", now) + NOW_TIME
            state["Stage"] = NOW_STAGE
        else:
            state["Stage"] = max(state.get("Stage") or 0, stage_for(remaining))
    if state.get("Status") == "Now" and now >= state.get("NowUntil", 0):
        state["Status"] = "Off"
        state["Stage"] = 0
    return state


def wanted_icon(state):
    if state.get("Status") in ("Running", "Now"):
        stage = state.get("Stage") or 0
        if 1 <= stage <= NOW_STAGE:
            return STAGES[stage - 1][2]
    return ORIGINAL_ICON


def set_icon(asset_id):
    boundary = "AbuseTimer" + uuid.uuid4().hex
    payload = json.dumps({"assetId": PLACE_ID, "icon": f"assets/{asset_id}"})
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"request\"\r\n"
            f"Content-Type: application/json\r\n\r\n{payload}\r\n--{boundary}--\r\n").encode()
    url = f"https://apis.roblox.com/assets/v1/assets/{PLACE_ID}?updateMask=icon"
    return request("PATCH", url, body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})


def main():
    if not API_KEY:
        sys.exit("Secret ROBLOX_API_KEY manquant dans GitHub.")
    now = int(time.time())
    raw = read_state()
    if raw is None:
        print("Aucun timer enregistre.")
        return
    state = advance(raw, now)
    icon = wanted_icon(state)
    changed = state != raw
    if state.get("AppliedIcon") != icon:
        if state.get("LockUntil", 0) > now:
            print("Un serveur du jeu est deja en train de changer l'icone.")
        else:
            status, text = set_icon(icon)
            if 200 <= status < 300:
                state["AppliedIcon"] = icon
                state.pop("Error", None)
                print(f"Icone changee -> {icon}")
            else:
                state["Error"] = f"GitHub : Open Cloud {status}"
                print(f"Echec du changement d'icone ({status}) : {text[:200]}")
            changed = True
    else:
        print(f"Rien a faire (statut {state.get('Status')}, icone {icon}).")
    if changed:
        write_state(state)


if __name__ == "__main__":
    main()
