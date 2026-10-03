"""Errores con un mensaje para la persona que usa la app.

Los servicios los lanzan sin saber de HTTP. La API los convierte en la respuesta con el
código de cada clase, y el cálculo en segundo plano los guarda como motivo del fallo.
"""


class UserError(ValueError):
    status_code = 400


class NotFound(UserError):
    status_code = 404


class Conflict(UserError):
    status_code = 409
