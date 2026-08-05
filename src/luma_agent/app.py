from __future__ import annotations

import argparse
import queue
import threading
import time

from .core import LumaCore


HELP = """Commandes:
  /help                      afficher cette aide
  /journal TEXTE             ajouter une observation volontaire
  /remember TITRE | TEXTE    créer un souvenir explicite important
  /prefer CLE | VALEUR       enregistrer une préférence explicite
  /projects                  afficher les projets
  /project ID | TEXTE        répondre à une demande d’un projet
  /done ID                   marquer un projet comme terminé
  /status                    afficher l'état mémoire et le modèle actif
  /pause                     activer/désactiver l'observation autorisée
  /sleep                     lancer la consolidation
  /quit                      quitter proprement
  Tout autre texte discute naturellement avec Luma.
"""


class ConsoleApp:
    def __init__(self, config_path: str | None = None):
        self.core = LumaCore(config_path)
        self.commands: queue.Queue[str] = queue.Queue()

    def _input_thread(self):
        while self.core.running:
            try:
                line = input().strip()
            except (EOFError, KeyboardInterrupt):
                line = "/quit"
            self.commands.put(line)
            if line == "/quit":
                return

    def handle(self, line: str):
        if not line:
            return
        if line == "/help":
            print(HELP)
        elif line.startswith("/journal "):
            self.core.memory.observe("journal", line[9:].strip(), "user", 0.6)
            print("Ajouté au journal.")
        elif line.startswith("/remember "):
            body = line[10:]
            if "|" not in body:
                print("Format: /remember TITRE | TEXTE")
                return
            title, content = [x.strip() for x in body.split("|", 1)]
            self.core.memory.remember("explicit", title, content, 0.95, 0.99, tags=["explicite"])
            print("Souvenir explicite enregistré.")
        elif line.startswith("/prefer "):
            body = line[8:]
            if "|" not in body:
                print("Format: /prefer CLE | VALEUR")
                return
            key, value = [x.strip() for x in body.split("|", 1)]
            self.core.memory.learn_preference(key, value, explicit=True)
            print("Préférence enregistrée.")
        elif line == "/projects":
            rows = self.core.project_rows()
            if not rows:
                print("Aucun projet actif.")
            for p in rows:
                print(f"#{p['id']} [{p['status']}] {p['title']} — {round(p['progress']*100)}%\n  {p['next_step']}")
        elif line.startswith("/project "):
            body = line[len("/project "):]
            if "|" not in body:
                print("Format: /project ID | TEXTE")
                return
            raw_id, guidance = [x.strip() for x in body.split("|", 1)]
            try:
                ok = self.core.projects.apply_guidance(int(raw_id), guidance)
            except ValueError:
                ok = False
            print("Consigne transmise au projet." if ok else "Projet introuvable ou consigne vide.")
        elif line.startswith("/done "):
            try:
                ok = self.core.projects.mark_done(int(line[len("/done "):].strip()))
            except ValueError:
                ok = False
            print("Projet terminé." if ok else "Projet introuvable.")
        elif line == "/status":
            print(self.core.status())
        elif line == "/pause":
            print("Observation en pause." if self.core.toggle_observation() else "Observation reprise.")
        elif line == "/sleep":
            self.core.sleep.run("sommeil demandé par l'utilisateur")
        elif line == "/quit":
            self.core.running = False
        else:
            print(f"{self.core.cfg.agent.name}: {self.core.dialogue.reply(line)}")

    def run(self):
        print(f"{self.core.cfg.agent.name} vit maintenant sur ce PC. Tape /help.")
        thread = threading.Thread(target=self._input_thread, daemon=True)
        thread.start()
        try:
            while self.core.running:
                while not self.commands.empty():
                    self.handle(self.commands.get_nowait())
                self.core.run_once()
                time.sleep(max(1, self.core.cfg.agent.tick_seconds))
        finally:
            self.core.close()
            print("Arrêt propre.")


def main():
    parser = argparse.ArgumentParser(description="Luma persistent AI companion")
    parser.add_argument("--config", default=None)
    args = parser.parse_args()
    ConsoleApp(args.config).run()


if __name__ == "__main__":
    main()
