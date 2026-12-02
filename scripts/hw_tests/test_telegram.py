"""Test du bot Telegram : message, photo avec boutons, et réception de la réponse."""
import json
import os
import time

os.environ.setdefault("LIBCAMERA_LOG_LEVELS", "*:ERROR")
import requests


def charger_env(chemin=".env"):
    env = {}
    with open(chemin) as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                cle, valeur = ligne.split("=", 1)
                env[cle.strip()] = valeur.strip()
    return env


env = charger_env()
CHAT_ID = int(env["TELEGRAM_CHAT_ID"])
API = f"https://api.telegram.org/bot{env['TELEGRAM_TOKEN']}/"


def appel(methode, **kwargs):
    reponse = requests.post(API + methode, timeout=70, **kwargs).json()
    if not reponse.get("ok"):
        raise RuntimeError(f"{methode} : {reponse.get('description')}")
    return reponse["result"]


# 1. Connexion
bot = appel("getMe")
print(f"1) Connecte au bot @{bot['username']}")

# 2. Message texte
appel("sendMessage", data={"chat_id": CHAT_ID, "text": "Test de connexion depuis le Raspberry Pi"})
print("2) Message envoye")

# 3. Photo avec boutons
from picamera2 import Picamera2
cam = Picamera2()
cam.configure(cam.create_still_configuration(main={"size": (1296, 972)}))
cam.start()
time.sleep(2)
cam.capture_file("telegram_test.jpg")
cam.stop()
cam.close()

anciens = appel("getUpdates", data={"offset": -1, "timeout": 0})   # ignorer les anciens messages
offset = anciens[-1]["update_id"] + 1 if anciens else None

boutons = {"inline_keyboard": [[
    {"text": "Ouvrir", "callback_data": "open"},
    {"text": "Refuser", "callback_data": "deny"},
]]}
with open("telegram_test.jpg", "rb") as photo:
    message = appel("sendPhoto",
                    data={"chat_id": CHAT_ID, "caption": "Quelqu'un sonne (test)",
                          "reply_markup": json.dumps(boutons)},
                    files={"photo": photo})
print("3) Photo envoyee. Appuyez sur un bouton dans Telegram (60 s)...")

# 4. Attente de la réponse
choix, fin = None, time.time() + 60
while choix is None and time.time() < fin:
    mises_a_jour = appel("getUpdates", data={
        "offset": offset, "timeout": 20,
        "allowed_updates": json.dumps(["callback_query"])})
    for maj in mises_a_jour:
        offset = maj["update_id"] + 1
        clic = maj.get("callback_query")
        # n'accepter que les clics sur CE message, dans VOTRE conversation
        if (not clic or clic["message"]["chat"]["id"] != CHAT_ID
                or clic["message"]["message_id"] != message["message_id"]):
            continue
        choix = clic["data"]
        appel("answerCallbackQuery", data={"callback_query_id": clic["id"], "text": "Recu !"})

resultat = {"open": "Porte ouverte (test)", "deny": "Acces refuse (test)",
            None: "Pas de reponse en 60 s"}[choix]
appel("editMessageCaption", data={"chat_id": CHAT_ID, "message_id": message["message_id"],
                                  "caption": f"Quelqu'un sonne (test)\n-> {resultat}"})
print(f"4) Reponse recue : {resultat}")
