"""
Fábrica da aplicação Flask (Application Factory).
Integra as camadas de Interface/MVC, Autenticação/Autorização (RNF-02),
Lógica de Negócio (GerenciadorSalas) e Repositório de Dados (SQLite).
"""

import os
from flask import Flask, g, render_template

from app.auth import load_logged_in_user
from app.db import close_db, init_db
from app.services import GerenciadorSalas


def create_app(test_config=None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)

    default_db = os.path.join(app.instance_path, "gerenciador_salas.db")
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "dev-equipe04-sistema-salas-2026"),
        DATABASE=default_db,
    )

    if test_config is not None:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    app.teardown_appcontext(close_db)
    app.before_request(load_logged_in_user)

    @app.context_processor
    def inject_global_context():
        """Injeta pendências do monitor (RNF-01) e papel atual em todos os templates."""
        pendencias_monitor = 0
        if getattr(g, "user", None) and g.user["papel"] == "monitor":
            pendencias_monitor = GerenciadorSalas.contar_pendencias_monitor(g.user["id"])
        return {
            "current_user": getattr(g, "user", None),
            "pendencias_monitor": pendencias_monitor,
        }

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("erro_403.html"), 403

    from app.routes import register_blueprints
    register_blueprints(app)

    with app.app_context():
        init_db(seed=not bool(test_config and test_config.get("SKIP_SEED")))

    return app
