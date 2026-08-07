from datetime import date
from http import HTTPStatus

from app.database import connect
from app.errors import ApiError
from app.security import utc_now


def save_session(user_id: int, data: dict) -> dict:
    try:
        client_id = str(data["clientSessionId"]).strip()
        country_id = str(data["countryId"]).strip()
        studied_on = date.fromisoformat(str(data["studiedOn"])).isoformat()
        duration = int(data["durationSeconds"])
        correct = int(data["correctAnswers"])
        total = int(data["totalQuestions"])
        if not client_id or not country_id or duration < 0 or total <= 0 or not 0 <= correct <= total:
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "Sesión de estudio inválida") from error
    with connect() as db:
        db.execute(
            """
            INSERT OR IGNORE INTO study_sessions(
                client_session_id,user_id,country_id,studied_on,
                duration_seconds,correct_answers,total_questions,created_at
            ) VALUES(?,?,?,?,?,?,?,?)
            """,
            (client_id, user_id, country_id, studied_on, duration, correct, total, utc_now()),
        )
    return {"message": "Progreso guardado"}


def summary(user_id: int, query: dict) -> dict:
    try:
        start = date.fromisoformat(query.get("start", [date.today().isoformat()])[0]).isoformat()
        end = date.fromisoformat(query.get("end", [date.today().isoformat()])[0]).isoformat()
    except ValueError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "Rango de fechas inválido") from error
    with connect() as db:
        rows = db.execute(
            """
            SELECT studied_on,SUM(duration_seconds) AS seconds,
                   SUM(correct_answers) AS correct,SUM(total_questions) AS questions
            FROM study_sessions
            WHERE user_id=? AND studied_on BETWEEN ? AND ?
            GROUP BY studied_on ORDER BY studied_on
            """,
            (user_id, start, end),
        ).fetchall()
    return {"days": [dict(row) for row in rows]}
