from flask import Flask, request, Response

app = Flask(__name__)

# Credenciales
USERNAME = 'Francisco'
PASSWORD = '651152098'

def check_auth(username, password):
    return username == USERNAME and password == PASSWORD

def authenticate():
    return Response(
        'Acceso no autorizado.\n'
        'Necesitas autenticarte.', 401,
        {'WWW-Authenticate': 'Basic realm="Login Required"'})

def requires_auth(f):
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return authenticate()
        return f(*args, **kwargs)
    decorated.__name__ = f.__name__
    return decorated

@app.route('/upload_csv', methods=['POST'])
@requires_auth
def upload_csv():
    if 'file' not in request.files:
        return 'No file part', 400
    file = request.files['file']
    if file.filename == '':
        return 'No selected file', 400
    if file:
        file.save(f"./received_{file.filename}")
        return 'File received', 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8001)
