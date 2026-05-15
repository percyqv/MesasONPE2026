#!/usr/bin/env python3
import http.server
import socketserver
import os
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlparse, parse_qs

PORT = int(os.getenv('PORT', '8000'))
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'analisis_mesas.db'


class ThreadingHTTPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True

class MyHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def _send_json(self, payload, status=200):
        encoded = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _get_analysis_payload(self, mesa: str):
        if not DB_PATH.exists():
            return {'error': 'No existe analisis_mesas.db. Ejecuta analisis_vecindad_mesas.py primero.'}, 404

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()
            summary = cur.execute(
                """
                SELECT *
                FROM mesa_analisis
                WHERE mesa = ?
                """,
                (mesa,),
            ).fetchone()

            if summary is None:
                return {'error': f'No existe analisis para mesa {mesa}'}, 404

            vecinos_5 = cur.execute(
                """
                  SELECT mesa_vecina, distancia_km, source, onpe_status, nombre_local, ubigeo,
                      lat, lon,
                                             votos_juntos, votos_renovacion, total_votos, total_votos_validos, mesa_diff_pct
                FROM mesa_vecinos
                WHERE mesa_ref = ? AND radio = '5km'
                ORDER BY distancia_km ASC, mesa_vecina ASC
                """,
                (mesa,),
            ).fetchall()

            vecinos_10 = cur.execute(
                """
                  SELECT mesa_vecina, distancia_km, source, onpe_status, nombre_local, ubigeo,
                      lat, lon,
                                             votos_juntos, votos_renovacion, total_votos, total_votos_validos, mesa_diff_pct
                FROM mesa_vecinos
                WHERE mesa_ref = ? AND radio IN ('5km', '10km')
                ORDER BY distancia_km ASC, mesa_vecina ASC
                """,
                (mesa,),
            ).fetchall()

            payload = {
                'mesa': mesa,
                'summary': dict(summary),
                'vecinos_5km': [dict(r) for r in vecinos_5],
                'vecinos_10km': [dict(r) for r in vecinos_10],
            }
            return payload, 200
        finally:
            conn.close()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/healthz':
            self._send_json({'ok': True, 'service': 'elecciones2026-web'})
            return

        if parsed.path == '/api/analisis':
            params = parse_qs(parsed.query)
            mesa = ''.join(ch for ch in (params.get('mesa', [''])[0]) if ch.isdigit())
            if len(mesa) > 6:
                mesa = mesa[-6:]
            mesa = mesa.zfill(6) if mesa else ''
            if not mesa:
                self._send_json({'error': 'Parametro mesa requerido'}, status=400)
                return

            payload, status = self._get_analysis_payload(mesa)
            self._send_json(payload, status=status)
            return

        super().do_GET()

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def log_message(self, format, *args):
        print(f"[{self.log_date_time_string()}] {format % args}")

if __name__ == '__main__':
    os.chdir(BASE_DIR)
    with ThreadingHTTPServer(('', PORT), MyHTTPRequestHandler) as httpd:
        print(f'🌐 Servidor web iniciado en: http://localhost:{PORT}')
        print(f'📂 Sirviendo archivos desde: {BASE_DIR}')
        print(f'🗺️  Abre: http://localhost:{PORT}/visualizador_mesas.html')
        print(f'⏹️  Presiona Ctrl+C para detener')
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print('\n✅ Servidor detenido')
