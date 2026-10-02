"""TC-04: copia diaria de la base."""

import os
import sqlite3
import time

import pytest

from app.services.backup import backup_database, backup_due, backups


@pytest.fixture
def base(tmp_path):
    path = tmp_path / "papa.db"
    con = sqlite3.connect(path)
    con.execute("create table projects (name text)")
    con.execute("insert into projects values ('2 Ruta')")
    con.commit()
    con.close()
    return path


def test_la_copia_tiene_los_datos(base, tmp_path):
    dest = backup_database(base, tmp_path / "backups", keep=14)
    con = sqlite3.connect(dest)
    assert con.execute("select name from projects").fetchall() == [("2 Ruta",)]
    con.close()
    assert [p.name for p in (tmp_path / "backups").iterdir()] == [dest.name]


def test_la_copia_se_hace_con_la_base_abierta_y_escribiendo(base, tmp_path):
    con = sqlite3.connect(base)
    con.execute("insert into projects values ('Lote Norte')")
    # Transacción abierta: la copia ve lo último confirmado y no se rompe.
    dest = backup_database(base, tmp_path / "backups", keep=14)
    con.rollback()
    con.close()
    with sqlite3.connect(dest) as copy:
        assert copy.execute("select count(*) from projects").fetchone() == (1,)


def test_quedan_solo_las_ultimas(base, tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 6):
        (folder / f"papa-202609{day:02d}-030000.db").write_bytes(b"")
    backup_database(base, folder, keep=3)
    names = [p.name for p in backups(folder)]
    assert len(names) == 3
    assert names[:2] == ["papa-20260904-030000.db", "papa-20260905-030000.db"]


def test_la_copia_toca_cuando_la_ultima_es_vieja(tmp_path):
    folder = tmp_path / "backups"
    assert backup_due(folder, 24)
    folder.mkdir()
    last = folder / "papa-20261001-030000.db"
    last.write_bytes(b"")
    now = time.time()
    os.utime(last, (now - 3600, now - 3600))
    assert not backup_due(folder, 24, now=now)
    os.utime(last, (now - 25 * 3600, now - 25 * 3600))
    assert backup_due(folder, 24, now=now)
