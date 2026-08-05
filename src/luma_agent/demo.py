from __future__ import annotations

from pathlib import Path
import tempfile

from .config import AutonomyConfig, MemoryConfig
from .db import Database
from .llm import HeuristicLLM
from .memory import MemorySystem
from .notifier import Notifier
from .projects import ProjectEngine
from .sleep import SleepManager


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "demo.sqlite3")
        memory = MemorySystem(db, HeuristicLLM(), 20)
        notifier = Notifier("Luma Demo")
        for text in [
            "Louis travaille sur NeuronForge et compare une cellule récurrente à ReLU.",
            "Louis relance un test NeuronForge sur des suites longues.",
            "Le résultat NeuronForge montre une stabilité intéressante.",
            "Louis ouvre un notebook sur la quantification INT4.",
            "Louis améliore un benchmark de quantification.",
            "Louis demande une nouvelle expérience NeuronForge.",
        ]:
            memory.observe("demo", text, "simulation", 0.55)
        memory.learn_preference("style_recherche", "expérimental et ambitieux", explicit=True)
        sleep = SleepManager(db, memory, notifier, MemoryConfig(database_path=str(Path(tmp)/"demo.sqlite3")), "Luma")
        report = sleep.run("démonstration")
        projects = ProjectEngine(db, memory, AutonomyConfig(max_active_projects=3), owner_name="Louis")
        project_id = projects.maybe_create_project()
        print("\n=== RÉSULTATS ===")
        print(f"Observations consolidées: {report.processed}")
        print(f"Souvenirs créés: {report.created}")
        print(f"Doublons fusionnés: {report.merged}")
        print(f"Liens de rêve créés: {report.links_created}")
        print(f"Projet autonome créé: {project_id}")
        for p in projects.active_projects():
            print(f"- {p['title']} | {p['purpose']}")
        db.close()


if __name__ == "__main__":
    main()
