import socket
import ubinascii
import os
import time
from conf import URL_SERVIDOR, USUARIO_SERVIDOR, PASSWORD_SERVIDOR, CODI_ESTACIO

def extraer_host_puerto(url):
    url = url.replace("http://", "")
    parts = url.split("/", 1)
    host_port = parts[0]
    path = "/" + parts[1] if len(parts) > 1 else "/"

    if ':' in host_port:
        host, port_str = host_port.split(':', 1)
        port = int(port_str)
    else:
        host = host_port
        port = 80
    return host, port, path

def enviar_csv(ruta_archivo, url, usuario, password):
    try:
        host, port, path = extraer_host_puerto(url)

        credentials = '{}:{}'.format(usuario, password)
        token = ubinascii.b2a_base64(credentials.encode()).decode().strip()

        boundary = '----Boundary123456'
        cabecera = (
            '--{}\r\n'
            'Content-Disposition: form-data; name="file"; filename="{}"\r\n'
            'Content-Type: text/csv\r\n\r\n'
        ).format(boundary, ruta_archivo)

        pie = '\r\n--{}--\r\n'.format(boundary)

        size_csv = os.stat(ruta_archivo)[6]
        size_total = len(cabecera.encode()) + size_csv + len(pie.encode())

        addr = socket.getaddrinfo(host, port)[0][-1]
        s = socket.socket()
        s.connect(addr)

        s.send(bytes('POST {} HTTP/1.1\r\n'.format(path), 'utf-8'))
        s.send(bytes('Host: {}\r\n'.format(host), 'utf-8'))
        s.send(bytes('Authorization: Basic {}\r\n'.format(token), 'utf-8'))
        s.send(bytes('Content-Type: multipart/form-data; boundary={}\r\n'.format(boundary), 'utf-8'))
        s.send(bytes('Content-Length: {}\r\n'.format(size_total), 'utf-8'))
        s.send(b'Connection: close\r\n')
        s.send(b'\r\n')

        s.send(cabecera.encode())

        with open(ruta_archivo, 'rb') as f:
            while True:
                chunk = f.read(512)
                if not chunk:
                    break
                s.send(chunk)

        s.send(pie.encode())

        response = b""
        while True:
            chunk = s.recv(1024)
            if not chunk:
                break
            response += chunk
        print(response.decode())

        s.close()

    except Exception as e:
        print("Error al enviar:", e)

def enviar_csv_al_servidor():
    ARCHIVO = CODI_ESTACIO + '_historico.csv'
    enviar_csv(ARCHIVO, URL_SERVIDOR, USUARIO_SERVIDOR, PASSWORD_SERVIDOR)

    time.sleep(1)

    ARCHIVO = CODI_ESTACIO + '_registros.csv'
    enviar_csv(ARCHIVO, URL_SERVIDOR, USUARIO_SERVIDOR, PASSWORD_SERVIDOR)
