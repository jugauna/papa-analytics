from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.api.deps import get_current_user, require_admin, require_editor
from app.models import User
from app.schemas import DepositoCreate, DepositoDeleteOut, DepositoFileOut, DepositoFlightOut
from app.services.deposito import (
    create_flight,
    delete_flight,
    list_flight_files,
    list_flights,
    save_flight_file,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/vuelos", response_model=list[DepositoFlightOut])
def get_flights():
    return list_flights()


@router.post("/vuelos", response_model=DepositoFlightOut)
def add_flight(payload: DepositoCreate, _: User = Depends(require_editor)):
    try:
        return create_flight(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/vuelos/{name}", response_model=DepositoDeleteOut)
def remove_flight(name: str, _: User = Depends(require_admin)):
    try:
        return delete_flight(name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/vuelos/{name}")
def get_flight(name: str):
    try:
        return list_flight_files(name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# Rutas sin async: FastAPI las corre en un hilo aparte y la copia no frena al resto de la app.
@router.post("/vuelos/{name}/archivos", response_model=DepositoFileOut)
def upload_file(
    name: str,
    file: UploadFile = File(...),
    overwrite: bool = Form(False),
    _: User = Depends(require_editor),
):
    try:
        saved = save_flight_file(name, file.filename or "archivo", file.file, overwrite=overwrite)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return saved
