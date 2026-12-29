import os
import sys
import time
import sqlite3
from decimal import Decimal

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

import config


TABEL = [
    "dim_customer",
    "dim_date",
    "dim_delivery_status",
    "dim_product_supply",
    "fact_supply_chain_orders",
]

KOLOM_TANGGAL = {
    "full_date",
    "registration_date",
    "last_restock_date",
}

INDEKS = [
    ("dim_customer", "customer_key"),
    ("dim_date", "date_key"),
    ("dim_delivery_status", "delivery_status_key"),
    ("dim_product_supply", "product_key"),
    ("fact_supply_chain_orders", "order_id_key"),
    ("fact_supply_chain_orders", "date_key"),
    ("fact_supply_chain_orders", "customer_key"),
    ("fact_supply_chain_orders", "product_key"),
    ("fact_supply_chain_orders", "delivery_status_key"),
]

BATCH_SIZE = 5000


def log(pesan):
    print(pesan, flush=True)


def rapikan_tipe(df):
    """Menyesuaikan tipe data sebelum disimpan ke SQLite."""

    for col in df.columns:

        if col in KOLOM_TANGGAL:
            df[col] = (
                pd.to_datetime(df[col], errors="coerce")
                .dt.strftime("%Y-%m-%d")
            )

        elif df[col].dtype == object:
            if df[col].map(
                lambda nilai: isinstance(nilai, Decimal)
            ).any():
                df[col] = pd.to_numeric(
                    df[col].astype(float),
                    errors="coerce"
                )

    return df


def hitung_baris(engine, tabel):
    """Menghitung jumlah data sebelum proses penyalinan."""

    with engine.connect() as conn:
        hasil = conn.execute(
            text(f"SELECT COUNT(*) FROM `{tabel}`")
        ).scalar_one()

    return hasil


def salin_tabel(engine, tujuan, tabel):
    """Menyalin satu tabel MySQL ke SQLite secara bertahap."""

    mulai = time.time()
    total = 0

    log(f"\n[{tabel}] Memeriksa jumlah data...")

    jumlah_data = hitung_baris(engine, tabel)

    log(f"[{tabel}] Total data: {jumlah_data:,} baris")
    log(f"[{tabel}] Mulai proses penyalinan...")

    with engine.connect() as conn:

        conn_stream = conn.execution_options(
            stream_results=True,
            max_row_buffer=BATCH_SIZE
        )

        query = text(f"SELECT * FROM `{tabel}`")

        iterator = pd.read_sql_query(
            query,
            conn_stream,
            chunksize=BATCH_SIZE
        )

        for nomor, potongan in enumerate(iterator, start=1):

            potongan = rapikan_tipe(potongan)

            potongan.to_sql(
                tabel,
                tujuan,
                if_exists="append",
                index=False,
                chunksize=BATCH_SIZE
            )

            total += len(potongan)

            if jumlah_data > 0:
                persen = total / jumlah_data * 100
            else:
                persen = 100

            log(
                f"[{tabel}] "
                f"{total:,}/{jumlah_data:,} baris "
                f"({persen:.1f}%) "
                f"- Batch {nomor}"
            )

    durasi = time.time() - mulai

    log(
        f"[{tabel}] SELESAI: "
        f"{total:,} baris dalam {durasi:.1f} detik."
    )

    return total


def salin_database(engine, path_tujuan):

    path_tujuan = str(path_tujuan)
    sementara = path_tujuan + ".tmp"

    jumlah = {}

    if os.path.exists(sementara):
        os.remove(sementara)

    tujuan = None

    try:

        log("\nMembuat database SQLite sementara...")

        tujuan = sqlite3.connect(
            sementara,
            timeout=60
        )

        tujuan.execute("PRAGMA journal_mode=OFF")
        tujuan.execute("PRAGMA synchronous=OFF")
        tujuan.execute("PRAGMA temp_store=MEMORY")

        for tabel in TABEL:

            jumlah[tabel] = salin_tabel(
                engine,
                tujuan,
                tabel
            )

        log("\nMembuat indeks SQLite...")

        for tabel, kolom in INDEKS:

            tujuan.execute(
                f"""
                CREATE INDEX IF NOT EXISTS
                idx_{tabel}_{kolom}
                ON `{tabel}`(`{kolom}`)
                """
            )

            log(f"Indeks {tabel}.{kolom} selesai.")

        tujuan.commit()

    except Exception:

        if tujuan is not None:
            tujuan.rollback()

        raise

    finally:

        if tujuan is not None:
            tujuan.close()

    log("\nMemvalidasi hasil SQLite...")

    validasi = sqlite3.connect(sementara)

    try:

        for tabel in TABEL:

            hasil = validasi.execute(
                f"SELECT COUNT(*) FROM `{tabel}`"
            ).fetchone()[0]

            if hasil != jumlah[tabel]:
                raise RuntimeError(
                    f"Jumlah data tabel {tabel} tidak cocok. "
                    f"MySQL={jumlah[tabel]}, SQLite={hasil}"
                )

            log(f"[VALID] {tabel}: {hasil:,} baris")

    finally:
        validasi.close()

    log("\nMemindahkan database sementara ke lokasi tujuan...")

    for percobaan in range(5):

        try:

            os.replace(sementara, path_tujuan)
            break

        except PermissionError:

            if percobaan == 4:
                raise RuntimeError(
                    "File SQLite masih digunakan aplikasi lain. "
                    "Tutup Streamlit atau DB Browser."
                )

            time.sleep(2)

    return jumlah


def main():

    log("=" * 55)
    log("MYSQL TO SQLITE EXPORT")
    log("=" * 55)

    engine = None

    try:

        url = URL.create(
            "mysql+pymysql",
            username=config.DB_USER,
            password=config.DB_PASSWORD,
            host=config.DB_HOST,
            port=int(config.DB_PORT),
            database=config.DB_NAME,
        )

        engine = create_engine(
            url,
            connect_args={
                "connect_timeout": 15
            },
            pool_pre_ping=True
        )

        log("\n[1/3] Memeriksa koneksi MySQL...")

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

        log("Koneksi MySQL berhasil!")

        config.DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        log("\n[2/3] Memulai ekspor...")
        log(f"Database sumber : {config.DB_NAME}")
        log(f"Database tujuan : {config.SQLITE_PATH}")
        log(f"Ukuran batch    : {BATCH_SIZE:,} baris")

        jumlah = salin_database(
            engine,
            config.SQLITE_PATH
        )

        log("\n[3/3] EKSPOR BERHASIL")
        log("=" * 55)

        for tabel, baris in jumlah.items():

            log(
                f"{tabel:<30} "
                f"{baris:>12,} baris"
            )

        log("-" * 55)

        log(
            f"TOTAL: {sum(jumlah.values()):,} baris"
        )

        log(
            f"\nLokasi SQLite: {config.SQLITE_PATH}"
        )

    except KeyboardInterrupt:

        log("\nProses dibatalkan oleh pengguna.")
        sys.exit(1)

    except Exception as error:

        log("\nEKSPOR GAGAL!")
        log(f"Jenis error: {type(error).__name__}")
        log(f"Detail: {error}")

        sys.exit(1)

    finally:

        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
