"""Unit & integration tests Hubungan Eksternal (generalaffair) — tanpa Postgres live."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.generalaffair.external_relations import router as er_router
from app.modules.generalaffair.external_relations import service as er_svc
from app.shared.errors import install_error_handling


class FakeDB:
    def __init__(self) -> None:
        self.regions: dict[int, dict[str, Any]] = {}
        self.region_reps: dict[int, dict[str, Any]] = {}
        self.external_orgs: dict[int, dict[str, Any]] = {}
        self.external_contacts: dict[int, dict[str, Any]] = {}
        self.individu: dict[int, dict[str, Any]] = {}
        self.employees: set[int] = set()
        self.sequences: dict[str, int] = {
            "personalia.seq_regionarea": 0,
            "personalia.seq_regionrepresentation": 0,
            "personalia.seq_externalorganization": 0,
            "personalia.seq_externalcontact": 0,
            "personalia.seq_individu": 0,
        }
        self.queries: list[tuple[str, tuple[Any, ...]]] = []

    def _rec(self, sql: str, args: tuple[Any, ...]) -> None:
        self.queries.append((sql, args))

    async def fetch_all(self, sql: str, *args: Any, conn: Any = None) -> list[dict[str, Any]]:
        self._rec(sql, args)
        s = " ".join(sql.split())

        if "FROM personalia.regionarea r" in s and "GROUP BY r.regionareaid" in s and "WHERE r.regionareaid" not in s:
            items = list(self.regions.values())
            if args and len(args) == 3:
                term = str(args[0]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                items = [
                    r for r in items
                    if term in (r["regionareacode"] or "").lower()
                    or term in (r["regionareaname"] or "").lower()
                ]
                limit, offset = int(args[1]), int(args[2])
            else:
                limit, offset = int(args[0]), int(args[1])
            items.sort(key=lambda r: (r["regionareacode"], r["regionareaid"]))
            out = []
            for r in items[offset: offset + limit]:
                cnt = sum(1 for rr in self.region_reps.values() if rr["regionareaid"] == r["regionareaid"])
                out.append({
                    "region_area_id": r["regionareaid"],
                    "region_area_code": r["regionareacode"],
                    "region_area_name": r["regionareaname"],
                    "representative_count": cnt,
                })
            return out

        if "FROM personalia.regionrepresentation rr" in s and "JOIN personalia.individu i" in s:
            region_id = int(args[0])
            reps = [rr for rr in self.region_reps.values() if rr["regionareaid"] == region_id]
            reps.sort(key=lambda rr: rr["regionrepresentionid"])
            rows: list[dict[str, Any]] = []
            term = None
            limit, offset = len(reps), 0
            if "LIMIT $" in s:
                if len(args) == 4:
                    term = str(args[1]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                    limit, offset = int(args[2]), int(args[3])
                else:
                    limit, offset = int(args[1]), int(args[2])
            for rr in reps:
                ind = self.individu[rr["individuid"]]
                if term:
                    hay = " ".join([
                        ind.get("individuname") or "",
                        ind.get("addressstreet") or "",
                        ind.get("addresscity") or "",
                        ind.get("phonenumber") or "",
                    ]).lower()
                    if term not in hay:
                        continue
                rows.append({
                    "region_representation_id": rr["regionrepresentionid"],
                    "individu_id": ind["individuid"],
                    "name": ind["individuname"],
                    "address_street": ind["addressstreet"],
                    "address_kecamatan": ind["addresskecamatan"],
                    "address_kelurahan": ind["addresskelurahan"],
                    "address_city": ind["addresscity"],
                    "phone_number": ind["phonenumber"],
                })
            return rows[offset: offset + limit]

        if "FROM personalia.externalorganization o" in s and "GROUP BY o.extorgid" in s and "WHERE o.extorgid" not in s:
            org_type = args[0]
            contact_type = args[1]
            org_contact_type = args[2]
            items = [o for o in self.external_orgs.values() if o["extorgtype"] == org_type]
            if len(args) == 6:
                term = str(args[3]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                items = [
                    o for o in items
                    if any(
                        term in (o.get(k) or "").lower()
                        for k in ("extorgcode", "extorgname", "extorgcity", "extorgaddress", "extorgdescription")
                    )
                ]
                limit, offset = int(args[4]), int(args[5])
            else:
                limit, offset = int(args[3]), int(args[4])
            items.sort(key=lambda o: ((o["extorgname"] or ""), o["extorgid"]))
            out = []
            for o in items[offset: offset + limit]:
                cnt = sum(
                    1 for c in self.external_contacts.values()
                    if c["extorgid"] == o["extorgid"]
                    and c["extcontacttype"] == contact_type
                    and c["extorgcontacttype"] == org_contact_type
                )
                out.append({
                    "ext_org_id": o["extorgid"],
                    "code": o["extorgcode"],
                    "name": o["extorgname"],
                    "address": o["extorgaddress"],
                    "city": o["extorgcity"],
                    "description": o["extorgdescription"],
                    "contact_count": cnt,
                })
            return out

        if "FROM personalia.externalcontact c" in s and "JOIN personalia.individu i" in s:
            org_id, contact_type, org_contact_type = int(args[0]), args[1], args[2]
            contacts = [
                c for c in self.external_contacts.values()
                if c["extorgid"] == org_id
                and c["extcontacttype"] == contact_type
                and c["extorgcontacttype"] == org_contact_type
            ]
            contacts.sort(key=lambda c: c["extcontactid"])
            term = None
            limit, offset = len(contacts), 0
            if "LIMIT $" in s:
                if len(args) == 6:
                    term = str(args[3]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                    limit, offset = int(args[4]), int(args[5])
                else:
                    limit, offset = int(args[3]), int(args[4])
            rows = []
            for c in contacts:
                ind = self.individu[c["individuid"]]
                if term:
                    hay = " ".join([
                        ind.get("individuname") or "",
                        ind.get("addressstreet") or "",
                        ind.get("addresscity") or "",
                        ind.get("phonenumber") or "",
                    ]).lower()
                    if term not in hay:
                        continue
                rows.append({
                    "ext_contact_id": c["extcontactid"],
                    "individu_id": ind["individuid"],
                    "name": ind["individuname"],
                    "address_street": ind["addressstreet"],
                    "address_kecamatan": ind["addresskecamatan"],
                    "address_kelurahan": ind["addresskelurahan"],
                    "address_city": ind["addresscity"],
                    "phone_number": ind["phonenumber"],
                })
            return rows[offset: offset + limit]

        raise AssertionError(f"Unexpected fetch_all SQL: {s}")

    async def fetch_one(self, sql: str, *args: Any, conn: Any = None) -> dict[str, Any] | None:
        self._rec(sql, args)
        s = " ".join(sql.split())

        if "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM personalia.regionarea r" in s:
            items = list(self.regions.values())
            if args:
                term = str(args[0]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                items = [
                    r for r in items
                    if term in (r["regionareacode"] or "").lower()
                    or term in (r["regionareaname"] or "").lower()
                ]
            return {"c": len(items)}

        if "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM personalia.regionrepresentation rr" in s:
            region_id = int(args[0])
            reps = [rr for rr in self.region_reps.values() if rr["regionareaid"] == region_id]
            if len(args) == 2:
                term = str(args[1]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                reps = [
                    rr for rr in reps
                    if term in " ".join([
                        self.individu[rr["individuid"]].get("individuname") or "",
                        self.individu[rr["individuid"]].get("addressstreet") or "",
                        self.individu[rr["individuid"]].get("addresscity") or "",
                        self.individu[rr["individuid"]].get("phonenumber") or "",
                    ]).lower()
                ]
            return {"c": len(reps)}

        if "FROM personalia.regionarea r LEFT JOIN personalia.regionrepresentation rr" in s and "WHERE r.regionareaid = $1" in s:
            r = self.regions.get(int(args[0]))
            if not r:
                return None
            cnt = sum(1 for rr in self.region_reps.values() if rr["regionareaid"] == r["regionareaid"])
            return {
                "region_area_id": r["regionareaid"],
                "region_area_code": r["regionareacode"],
                "region_area_name": r["regionareaname"],
                "representative_count": cnt,
            }

        if "FROM personalia.regionarea WHERE regionareaid = $1" in s:
            r = self.regions.get(int(args[0]))
            if not r:
                return None
            return {
                "region_area_id": r["regionareaid"],
                "region_area_code": r["regionareacode"],
                "region_area_name": r["regionareaname"],
                "regionareaid": r["regionareaid"],
            }

        if "LOWER(TRIM(COALESCE(regionareacode, ''))) = LOWER($1)" in s:
            code, exclude_id = args[0].strip().lower(), args[1]
            for r in self.regions.values():
                if r["regionareaid"] != exclude_id and (r["regionareacode"] or "").strip().lower() == code:
                    return {"regionareaid": r["regionareaid"]}
            return None

        if "LOWER(TRIM(COALESCE(regionareaname, ''))) = LOWER($1)" in s:
            name, exclude_id = args[0].strip().lower(), args[1]
            for r in self.regions.values():
                if r["regionareaid"] != exclude_id and (r["regionareaname"] or "").strip().lower() == name:
                    return {"regionareaid": r["regionareaid"]}
            return None

        if "SELECT 1 AS x FROM personalia.regionrepresentation WHERE regionareaid = $1" in s:
            rid = int(args[0])
            for rr in self.region_reps.values():
                if rr["regionareaid"] == rid:
                    return {"x": 1}
            return None

        if "SELECT rr.regionrepresentionid, rr.individuid FROM personalia.regionrepresentation rr" in s:
            rep_id, reg_id = int(args[0]), int(args[1])
            rr = self.region_reps.get(rep_id)
            if rr and rr["regionareaid"] == reg_id:
                return {"regionrepresentionid": rr["regionrepresentionid"], "individuid": rr["individuid"]}
            return None

        if "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM personalia.externalorganization o" in s:
            org_type = args[0]
            items = [o for o in self.external_orgs.values() if o["extorgtype"] == org_type]
            if len(args) == 2:
                term = str(args[1]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                items = [
                    o for o in items
                    if any(
                        term in (o.get(k) or "").lower()
                        for k in ("extorgcode", "extorgname", "extorgcity", "extorgaddress", "extorgdescription")
                    )
                ]
            return {"c": len(items)}

        if "FROM personalia.externalorganization o LEFT JOIN personalia.externalcontact c" in s:
            org_id, org_type, contact_type, org_contact_type = int(args[0]), args[1], args[2], args[3]
            o = self.external_orgs.get(org_id)
            if not o or o["extorgtype"] != org_type:
                return None
            cnt = sum(
                1 for c in self.external_contacts.values()
                if c["extorgid"] == org_id
                and c["extcontacttype"] == contact_type
                and c["extorgcontacttype"] == org_contact_type
            )
            return {
                "ext_org_id": o["extorgid"],
                "code": o["extorgcode"],
                "name": o["extorgname"],
                "address": o["extorgaddress"],
                "city": o["extorgcity"],
                "description": o["extorgdescription"],
                "contact_count": cnt,
            }

        if "FROM personalia.externalorganization WHERE extorgid = $1 AND extorgtype = $2" in s:
            o = self.external_orgs.get(int(args[0]))
            if not o or o["extorgtype"] != args[1]:
                return None
            return {
                "extorgid": o["extorgid"],
                "ext_org_id": o["extorgid"],
                "code": o["extorgcode"],
                "name": o["extorgname"],
                "address": o["extorgaddress"],
                "city": o["extorgcity"],
                "description": o["extorgdescription"],
            }

        if "LOWER(TRIM(extorgcode)) = LOWER($2)" in s:
            org_type, code, exclude_id = args[0], args[1].strip().lower(), args[2]
            for o in self.external_orgs.values():
                if (
                    o["extorgtype"] == org_type
                    and o["extorgid"] != exclude_id
                    and o["extorgcode"]
                    and o["extorgcode"].strip().lower() == code
                ):
                    return {"extorgid": o["extorgid"]}
            return None

        if "SELECT 1 AS x FROM personalia.externalcontact WHERE extorgid = $1" in s:
            org_id = int(args[0])
            for c in self.external_contacts.values():
                if c["extorgid"] == org_id:
                    return {"x": 1}
            return None

        if "SELECT CAST(COUNT(*) AS INTEGER) AS c FROM personalia.externalcontact c" in s:
            org_id, contact_type, org_contact_type = int(args[0]), args[1], args[2]
            items = [
                c for c in self.external_contacts.values()
                if c["extorgid"] == org_id
                and c["extcontacttype"] == contact_type
                and c["extorgcontacttype"] == org_contact_type
            ]
            if len(args) == 4:
                term = str(args[3]).strip("%").replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\").lower()
                items = [
                    c for c in items
                    if term in " ".join([
                        self.individu[c["individuid"]].get("individuname") or "",
                        self.individu[c["individuid"]].get("addressstreet") or "",
                        self.individu[c["individuid"]].get("addresscity") or "",
                        self.individu[c["individuid"]].get("phonenumber") or "",
                    ]).lower()
                ]
            return {"c": len(items)}

        if "SELECT c.extcontactid, c.individuid FROM personalia.externalcontact c" in s:
            cid, oid, ct, oct_, ot = int(args[0]), int(args[1]), args[2], args[3], args[4]
            c = self.external_contacts.get(cid)
            o = self.external_orgs.get(oid)
            if (
                c and o
                and c["extorgid"] == oid
                and c["extcontacttype"] == ct
                and c["extorgcontacttype"] == oct_
                and o["extorgtype"] == ot
            ):
                return {"extcontactid": c["extcontactid"], "individuid": c["individuid"]}
            return None

        raise AssertionError(f"Unexpected fetch_one SQL: {s}")


class FakeConn:
    def __init__(self, db: FakeDB) -> None:
        self.db = db

    async def execute(self, sql: str, *args: Any) -> str:
        self.db._rec(sql, args)
        s = " ".join(sql.split())

        if "SELECT pg_advisory_xact_lock" in s:
            return "SELECT 1"

        if s.startswith("INSERT INTO personalia.regionarea"):
            rid, code, name = int(args[0]), args[1], args[2]
            self.db.regions[rid] = {"regionareaid": rid, "regionareacode": code, "regionareaname": name}
            return "INSERT 0 1"

        if s.startswith("UPDATE personalia.regionarea"):
            code, name, rid = args[0], args[1], int(args[2])
            self.db.regions[rid]["regionareacode"] = code
            self.db.regions[rid]["regionareaname"] = name
            return "UPDATE 1"

        if s.startswith("DELETE FROM personalia.regionarea"):
            self.db.regions.pop(int(args[0]), None)
            return "DELETE 1"

        if s.startswith("INSERT INTO personalia.individu"):
            iid, name, street, kec, kel, city, phone, branch = args
            self.db.individu[int(iid)] = {
                "individuid": int(iid),
                "individuname": name,
                "addressstreet": street,
                "addresskecamatan": kec,
                "addresskelurahan": kel,
                "addresscity": city,
                "phonenumber": phone,
                "branchcode": branch,
                # PII sensitif karyawan yang TIDAK BOLEH diekspos:
                "identitynumber": "3201010101010001",
                "accountno": "1234567890",
            }
            return "INSERT 0 1"

        if s.startswith("UPDATE personalia.individu"):
            name, street, kec, kel, city, phone, iid = args
            row = self.db.individu[int(iid)]
            row.update({
                "individuname": name,
                "addressstreet": street,
                "addresskecamatan": kec,
                "addresskelurahan": kel,
                "addresscity": city,
                "phonenumber": phone,
            })
            return "UPDATE 1"

        if s.startswith("DELETE FROM personalia.individu"):
            self.db.individu.pop(int(args[0]), None)
            return "DELETE 1"

        if s.startswith("INSERT INTO personalia.regionrepresentation"):
            rep_id, iid, reg_id = int(args[0]), int(args[1]), int(args[2])
            self.db.region_reps[rep_id] = {
                "regionrepresentionid": rep_id,
                "individuid": iid,
                "regionareaid": reg_id,
            }
            return "INSERT 0 1"

        if s.startswith("INSERT INTO personalia.externalorganization"):
            oid, code, name, addr, city, desc, otype = args
            self.db.external_orgs[int(oid)] = {
                "extorgid": int(oid),
                "extorgcode": code,
                "extorgname": name,
                "extorgaddress": addr,
                "extorgcity": city,
                "extorgdescription": desc,
                "extorgtype": otype,
            }
            return "INSERT 0 1"

        if s.startswith("UPDATE personalia.externalorganization"):
            code, name, addr, city, desc, oid, otype = args
            org = self.db.external_orgs[int(oid)]
            assert org["extorgtype"] == otype
            org.update({
                "extorgcode": code,
                "extorgname": name,
                "extorgaddress": addr,
                "extorgcity": city,
                "extorgdescription": desc,
            })
            return "UPDATE 1"

        if s.startswith("DELETE FROM personalia.externalorganization"):
            oid, otype = int(args[0]), args[1]
            org = self.db.external_orgs.get(oid)
            if org and org["extorgtype"] == otype:
                self.db.external_orgs.pop(oid)
            return "DELETE 1"

        if s.startswith("INSERT INTO personalia.externalcontact"):
            cid, iid, ctype, oid, octype = args
            self.db.external_contacts[int(cid)] = {
                "extcontactid": int(cid),
                "individuid": int(iid),
                "extcontacttype": ctype,
                "extorgid": int(oid),
                "extorgcontacttype": octype,
            }
            return "INSERT 0 1"

        raise AssertionError(f"Unexpected execute SQL: {s}")

    async def fetchval(self, sql: str, *args: Any) -> Any:
        self.db._rec(sql, args)
        s = " ".join(sql.split())

        if "SELECT COALESCE(MAX(" in s:
            if "personalia.regionarea" in s:
                return max(self.db.regions.keys(), default=0)
            if "personalia.regionrepresentation" in s:
                return max(self.db.region_reps.keys(), default=0)
            if "personalia.externalorganization" in s:
                return max(self.db.external_orgs.keys(), default=0)
            if "personalia.externalcontact" in s:
                return max(self.db.external_contacts.keys(), default=0)
            if "personalia.individu" in s:
                return max(self.db.individu.keys(), default=0)

        if "SELECT nextval('" in s:
            seq = s.split("SELECT nextval('")[1].split("'")[0]
            self.db.sequences[seq] += 1
            return self.db.sequences[seq]

        if "SELECT setval('" in s:
            seq = s.split("SELECT setval('")[1].split("'")[0]
            self.db.sequences[seq] = int(args[0])
            return self.db.sequences[seq]

        raise AssertionError(f"Unexpected fetchval SQL: {s}")

    async def fetchrow(self, sql: str, *args: Any) -> dict[str, Any] | None:
        self.db._rec(sql, args)
        s = " ".join(sql.split())

        if s.startswith("DELETE FROM personalia.regionrepresentation"):
            rep_id, reg_id = int(args[0]), int(args[1])
            rr = self.db.region_reps.get(rep_id)
            if rr and rr["regionareaid"] == reg_id:
                self.db.region_reps.pop(rep_id)
                return {"individuid": rr["individuid"]}
            return None

        if s.startswith("DELETE FROM personalia.externalcontact"):
            cid, oid, ct, oct_, ot = int(args[0]), int(args[1]), args[2], args[3], args[4]
            c = self.db.external_contacts.get(cid)
            o = self.db.external_orgs.get(oid)
            if (
                c and o
                and c["extorgid"] == oid
                and c["extcontacttype"] == ct
                and c["extorgcontacttype"] == oct_
                and o["extorgtype"] == ot
            ):
                self.db.external_contacts.pop(cid)
                return {"individuid": c["individuid"]}
            return None

        if "SELECT individuid FROM personalia.individu WHERE individuid = $1 FOR UPDATE" in s:
            iid = int(args[0])
            return {"individuid": iid} if iid in self.db.individu else None

        if "FROM personalia.employee WHERE individuid = $1" in s:
            iid = int(args[0])
            return {"used": 1} if iid in self.db.employees else None

        if "FROM personalia.regionrepresentation WHERE individuid = $1" in s:
            iid = int(args[0])
            return {"used": 1} if any(r["individuid"] == iid for r in self.db.region_reps.values()) else None

        if "FROM personalia.externalcontact WHERE individuid = $1" in s:
            iid = int(args[0])
            return {"used": 1} if any(c["individuid"] == iid for c in self.db.external_contacts.values()) else None

        raise AssertionError(f"Unexpected fetchrow SQL: {s}")


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDB()
    conn = FakeConn(db)

    @asynccontextmanager
    async def tx():
        yield conn

    async def ok_ping():
        return True

    monkeypatch.setattr(er_svc, "fetch_all", db.fetch_all)
    monkeypatch.setattr(er_svc, "fetch_one", db.fetch_one)
    monkeypatch.setattr(er_svc, "transaction", tx)
    monkeypatch.setattr(er_router, "ping", ok_ping)
    return db


@pytest.fixture
def client(fake_db):
    app = FastAPI()
    install_error_handling(app)
    app.include_router(er_router.router, prefix="/api")
    return TestClient(app)


BASE = "/api/generalaffair/external-relations"


def test_region_and_representative_crud_and_guards(client, fake_db):
    # Create region (code uppercased, duplicate code/name -> 409)
    r = client.post(f"{BASE}/regions", json={"region_area_code": " jkt ", "region_area_name": "Kanwil Jakarta"})
    assert r.status_code == 201, r.text
    rid = r.json()["data"]["region_area_id"]
    assert r.json()["data"]["region_area_code"] == "JKT"

    assert client.post(f"{BASE}/regions", json={"region_area_code": "jkt", "region_area_name": "Lain"}).status_code == 409
    assert client.post(f"{BASE}/regions", json={"region_area_code": "BDG", "region_area_name": "kanwil jakarta"}).status_code == 409

    # Search escapes % / _
    assert client.get(f"{BASE}/regions?search=100%25_test").json()["data"]["rows"] == []
    assert len(client.get(f"{BASE}/regions?search=jkt").json()["data"]["rows"]) == 1

    # Add representative
    rep = client.post(
        f"{BASE}/regions/{rid}/representatives",
        json={
            "name": "Ahmad",
            "address_street": "Jl. Merdeka 1",
            "address_kecamatan": "Gambir",
            "address_kelurahan": "Gambir",
            "address_city": "Jakarta Pusat",
            "phone_number": "08120001",
            "branch_code": "002",
        },
    )
    assert rep.status_code == 201, rep.text
    rep_data = rep.json()["data"]
    rep_id = rep_data["region_representation_id"]
    ind_id = rep_data["individu_id"]
    assert fake_db.individu[ind_id]["branchcode"] == "002"

    # Detail & list representatives + PII projection check
    detail = client.get(f"{BASE}/regions/{rid}")
    assert detail.status_code == 200
    rep_row = detail.json()["data"]["representatives"][0]
    assert rep_row["name"] == "Ahmad"
    assert "identitynumber" not in rep_row and "accountno" not in rep_row

    # Cannot delete region while it has representatives (409 IN_USE)
    del_in_use = client.delete(f"{BASE}/regions/{rid}")
    assert del_in_use.status_code == 409
    assert del_in_use.json()["error"]["code"] == "IN_USE"

    # Parent-child mismatch -> 404
    r2 = client.post(f"{BASE}/regions", json={"region_area_code": "SBY", "region_area_name": "Kanwil Surabaya"})
    rid2 = r2.json()["data"]["region_area_id"]
    assert client.put(f"{BASE}/regions/{rid2}/representatives/{rep_id}", json={"name": "Hack"}).status_code == 404
    assert client.delete(f"{BASE}/regions/{rid2}/representatives/{rep_id}").status_code == 404

    # Update representative preserves branchcode
    upd = client.put(
        f"{BASE}/regions/{rid}/representatives/{rep_id}",
        json={"name": "Ahmad Baru", "address_city": "Jakarta", "branch_code": "999"},
    )
    assert upd.status_code == 200
    assert fake_db.individu[ind_id]["individuname"] == "Ahmad Baru"
    assert fake_db.individu[ind_id]["branchcode"] == "002"

    # Delete representative deletes unused individu
    del_rep = client.delete(f"{BASE}/regions/{rid}/representatives/{rep_id}")
    assert del_rep.status_code == 200
    assert del_rep.json()["data"]["individu_deleted"] is True
    assert ind_id not in fake_db.individu

    # Update and delete region
    assert client.put(f"{BASE}/regions/{rid}", json={"region_area_code": "JKT1", "region_area_name": "Jakarta 1"}).status_code == 200
    assert client.delete(f"{BASE}/regions/{rid}").status_code == 200
    assert client.get(f"{BASE}/regions/{rid}").status_code == 404


def test_islamic_org_and_news_agency_discriminator_isolation(client, fake_db):
    # Create 1 Islamic Org ('I') & 1 News Agency ('N') with same code allowed across different extorgtype
    org_r = client.post(
        f"{BASE}/islamic-organizations",
        json={"code": "ORG01", "name": "BAZNAS Pusat", "address": "Jl. Matraman", "city": "Jakarta", "description": "Mitra"},
    )
    assert org_r.status_code == 201
    org_id = org_r.json()["data"]["ext_org_id"]
    assert fake_db.external_orgs[org_id]["extorgtype"] == "I"

    # Duplicate code within 'I' -> 409
    assert client.post(f"{BASE}/islamic-organizations", json={"code": "org01", "name": "Lain"}).status_code == 409

    # Same code in News Agency ('N') succeeds
    news_r = client.post(
        f"{BASE}/news-agencies",
        json={"code": "ORG01", "name": "Antara", "city": "Jakarta"},
    )
    assert news_r.status_code == 201
    news_id = news_r.json()["data"]["ext_org_id"]
    assert fake_db.external_orgs[news_id]["extorgtype"] == "N"

    # Add contact & journalist
    c1 = client.post(f"{BASE}/islamic-organizations/{org_id}/contacts", json={"name": "Ustadz Ali", "branch_code": "001"})
    assert c1.status_code == 201
    c1_id = c1.json()["data"]["ext_contact_id"]
    assert fake_db.external_contacts[c1_id]["extcontacttype"] == "O"
    assert fake_db.external_contacts[c1_id]["extorgcontacttype"] == "I"

    j1 = client.post(f"{BASE}/news-agencies/{news_id}/journalists", json={"name": "Reporter Budi", "branch_code": "001"})
    assert j1.status_code == 201
    j1_id = j1.json()["data"]["ext_contact_id"]
    assert fake_db.external_contacts[j1_id]["extcontacttype"] == "O"
    assert fake_db.external_contacts[j1_id]["extorgcontacttype"] == "J"

    # Cross-type isolation (404 across endpoints, never leaked in lists)
    assert client.get(f"{BASE}/news-agencies/{org_id}").status_code == 404
    assert client.put(f"{BASE}/news-agencies/{org_id}", json={"name": "X"}).status_code == 404
    assert client.delete(f"{BASE}/news-agencies/{org_id}").status_code == 404
    assert client.get(f"{BASE}/news-agencies/{org_id}/journalists").status_code == 404
    assert client.post(f"{BASE}/news-agencies/{org_id}/journalists", json={"name": "X"}).status_code == 404
    assert client.put(f"{BASE}/news-agencies/{news_id}/journalists/{c1_id}", json={"name": "X"}).status_code == 404
    assert client.delete(f"{BASE}/news-agencies/{news_id}/journalists/{c1_id}").status_code == 404

    assert client.get(f"{BASE}/islamic-organizations/{news_id}").status_code == 404
    assert client.put(f"{BASE}/islamic-organizations/{org_id}/contacts/{j1_id}", json={"name": "X"}).status_code == 404
    assert client.delete(f"{BASE}/islamic-organizations/{org_id}/contacts/{j1_id}").status_code == 404

    islamic_list = client.get(f"{BASE}/islamic-organizations").json()["data"]["rows"]
    news_list = client.get(f"{BASE}/news-agencies").json()["data"]["rows"]
    assert [r["ext_org_id"] for r in islamic_list] == [org_id]
    assert [r["ext_org_id"] for r in news_list] == [news_id]

    # IN_USE guard on delete org with contact
    assert client.delete(f"{BASE}/islamic-organizations/{org_id}").status_code == 409
    assert client.delete(f"{BASE}/news-agencies/{news_id}").status_code == 409

    # Cleanup contacts then orgs
    assert client.delete(f"{BASE}/islamic-organizations/{org_id}/contacts/{c1_id}").status_code == 200
    assert client.delete(f"{BASE}/islamic-organizations/{org_id}").status_code == 200
    assert client.delete(f"{BASE}/news-agencies/{news_id}/journalists/{j1_id}").status_code == 200
    assert client.delete(f"{BASE}/news-agencies/{news_id}").status_code == 200


def test_delete_contact_preserves_shared_individu_used_by_employee_or_other_link(client, fake_db):
    org_r = client.post(f"{BASE}/islamic-organizations", json={"name": "FOZ"})
    org_id = org_r.json()["data"]["ext_org_id"]
    c_r = client.post(f"{BASE}/islamic-organizations/{org_id}/contacts", json={"name": "Karyawan Merangkap"})
    cid = c_r.json()["data"]["ext_contact_id"]
    ind_id = c_r.json()["data"]["individu_id"]

    # Tandai individu dipakai oleh personalia.employee
    fake_db.employees.add(ind_id)

    del_res = client.delete(f"{BASE}/islamic-organizations/{org_id}/contacts/{cid}")
    assert del_res.status_code == 200
    assert del_res.json()["data"]["deleted"] is True
    assert del_res.json()["data"]["individu_deleted"] is False
    assert cid not in fake_db.external_contacts
    assert ind_id in fake_db.individu

    # Cek query SQL menggunakan FOR UPDATE dan personalia.employee
    all_sql = "\n".join(q for q, _ in fake_db.queries)
    assert "FROM personalia.individu WHERE individuid = $1 FOR UPDATE" in all_sql
    assert "FROM personalia.employee WHERE individuid = $1" in all_sql


def test_sql_safety_and_validation_rules(client, fake_db):
    # Validation 422
    assert client.post(f"{BASE}/regions", json={"region_area_code": "   ", "region_area_name": "Test"}).status_code == 422
    assert client.post(f"{BASE}/regions", json={"region_area_code": "12345678901", "region_area_name": "Test"}).status_code == 422
    assert client.post(f"{BASE}/islamic-organizations", json={"name": "   "}).status_code == 422
    assert client.get(f"{BASE}/regions?page_size=201").status_code == 422

    # Run a representative flow to inspect all SQL
    rid = client.post(f"{BASE}/regions", json={"region_area_code": "R1", "region_area_name": "Wilayah 1"}).json()["data"]["region_area_id"]
    rep_id = client.post(f"{BASE}/regions/{rid}/representatives", json={"name": "Kontak 1"}).json()["data"]["region_representation_id"]
    client.get(f"{BASE}/regions?search=W")
    client.get(f"{BASE}/regions/{rid}/representatives?search=K")
    client.delete(f"{BASE}/regions/{rid}/representatives/{rep_id}")

    for sql, _ in fake_db.queries:
        low = sql.lower()
        assert "::" not in sql, f"Postgres :: cast forbidden: {sql}"
        assert "select *" not in low and "i.*" not in low, f"SELECT * forbidden: {sql}"
        for forbidden_table in ("islamorganization", "islamorgcontactperson", "newsagency", "journalist"):
            assert forbidden_table not in low, f"Empty table {forbidden_table} touched: {sql}"
        for sensitive_col in ("identitynumber", "birthdate", "accountno", "emailpersonal", "mobilenumberpersonal"):
            assert sensitive_col not in low, f"Sensitive PII column {sensitive_col} queried: {sql}"
        if "ilike" in low:
            assert "escape '\\'" in low, f"ILIKE missing ESCAPE: {sql}"

    assert any("nextval('personalia.seq_regionarea')" in q for q, _ in fake_db.queries)
    assert any("nextval('personalia.seq_regionrepresentation')" in q for q, _ in fake_db.queries)
    assert any("nextval('personalia.seq_individu')" in q for q, _ in fake_db.queries)
    assert any("regionrepresentionid" in q for q, _ in fake_db.queries)
