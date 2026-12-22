"""Registro centralizado dos Blueprints MVC por ator/módulo."""

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from app.routes.main import bp as main_bp
    from app.routes.mantenedor import bp as mantenedor_bp
    from app.routes.coordenador import bp as coordenador_bp
    from app.routes.monitor import bp as monitor_bp
    from app.routes.professor import bp as professor_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(mantenedor_bp)
    app.register_blueprint(coordenador_bp)
    app.register_blueprint(monitor_bp)
    app.register_blueprint(professor_bp)
