# WS65LP 

from conf import CODI_ESTACIO, SSID, PASSWORD, INTERVALO, CORRECCION_PLUVIOMETRO, CORRECCION_VELETA
from enviar_csv_al_servidor import enviar_csv_al_servidor
from machine import UART, freq, reset, lightsleep
import os
import gc
import network
import ntptime
import time


def conectar_wifi(ssid, password, max_espera=10):

    def es_dst_europa(tm):
        year = tm[0]
        marzo_31 = time.mktime((year, 3, 31, 2, 0, 0, 0, 0))
        marzo_tm = time.localtime(marzo_31)
        ultimo_domingo_marzo = 31 - marzo_tm[6]

        octubre_31 = time.mktime((year, 10, 31, 3, 0, 0, 0, 0))
        octubre_tm = time.localtime(octubre_31)
        ultimo_domingo_octubre = 31 - octubre_tm[6]

        y, m, d, H, M, S, w, yday = tm
        fecha_actual = time.mktime((y, m, d, H, M, S, 0, 0))

        inicio_dst = time.mktime((year, 3, ultimo_domingo_marzo, 2, 0, 0, 0, 0))
        fin_dst = time.mktime((year, 10, ultimo_domingo_octubre, 3, 0, 0, 0, 0))

        return inicio_dst <= fecha_actual < fin_dst

    def hora_local_madrid():
        utc = time.localtime()  # Hora UTC tras ntptime.settime()
        offset = 1  # Invierno
        if es_dst_europa(utc):
            offset = 2  # Verano
        total_segundos = time.mktime(utc) + offset * 3600
        return time.localtime(total_segundos)

    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if not wlan.isconnected():
        print("Conectando a Wi-Fi...")
        wlan.connect(ssid, password)
        inicio = time.time()
        while not wlan.isconnected():
            if time.time() - inicio > max_espera:
                raise ConnectionError(f"No se pudo conectar en {max_espera} segundos")
            time.sleep(0.5)
    print("Wi-Fi conectada:", wlan.ifconfig()[0])

    try:
        print("Sincronizando hora NTP...")
        ntptime.settime()
        t1 = time.time()
        ntptime.settime()
        t2 = time.time()
        diferencia = abs(t2 - t1)
        if diferencia > 10: # Si la diferencia es mayor a 10 segundos, no se considera válida, detecta fechas corruptas
            raise ValueError("No se pudo sincronizar la hora, se ha recibido una fecha incoherente:")
        ahora = hora_local_madrid()
        print("Hora sincronizada (Madrid): {:04d}/{:02d}/{:02d} {:02d}:{:02d}:{:02d}".format(*ahora[:6]))
    except Exception as e:
        print("No se pudo sincronizar la hora:", e)

    # wlan.active(False) # Configurar modo de ahorro de energía
    return wlan, ahora


def get_bits(data, start_bit, num_bits):

    val = 0
    for i in range(num_bits):
        byte_idx = (start_bit + i) // 8
        bit_idx = 7 - ((start_bit + i) % 8)
        bit = (data[byte_idx] >> bit_idx) & 1
        val = (val << 1) | bit
    return val


def parse_frame(frame: bytes) -> dict:

    # Extraemos wind_dir de bits específicos:
    dir_raw = frame[2] | ((frame[3] & 0x80) << 1)
    wind_dir = None
    if dir_raw != 0x1FF: # 0x1FF es un valor especial que indica "sin dirección"
        #wind_dir = dir_raw if dir_raw < 360 else dir_raw - 360 # Ajustar a rango 0-359
        wind_dir = (dir_raw + CORRECCION_VELETA) % 360 # Ajustar a rango 0-359

    idx = 0
    def get(n):
        nonlocal idx
        v = get_bits(frame, idx, n)
        idx += n
        return v

    get(16); get(9); get(2)
    wsp_8 = get(1)
    low_bat = bool(get(1))
    tmp_raw = get(11)
    hum_raw = get(8)
    wsp_h = get(4)
    wsp_l = get(4)
    gust_h = get(4)
    gust_l = get(4)
    rain_raw = get(16)
    uv_raw = get(16)
    light_raw = get(24)
    get(8); get(8)
    pres_raw = get(24)

    wsp_pulses = ((wsp_8 << 8) | (wsp_h << 4) | wsp_l) / 8.0
    gust_pulses = (gust_h << 4) | gust_l

    return {
        "wind_dir_deg": wind_dir,
        "wind_speed_m/s": round(wsp_pulses * 0.51, 2),
        "gust_speed_m/s": round(gust_pulses * 0.51, 2),
        "temperature_C": None if tmp_raw == 0x7FF else round((tmp_raw - 400) / 10.0, 1),
        "humidity_%": None if hum_raw == 0xFF else hum_raw,
        "rain_mm": round((rain_raw * 0.254)*CORRECCION_PLUVIOMETRO, 3),
        "uv_index": uv_raw,
        "light_lux": round(light_raw / 10.0, 1),
        "pressure_hPa": round(pres_raw / 100.0, 2),
        "low_battery": low_bat,
    }


def leer_estacion():

    FRAME_LEN = 21
    START_BYTE = 0x24  # '$'

    uart = UART(1, baudrate=9600, bits=8, parity=None, stop=2, rx=33, tx=32)
    buffer = bytearray()

    while True:
        if uart.any():
            byte = uart.read(1)
            if byte:
                buffer += byte
                # Si el buffer crece mucho sin encontrar trama válida, limpiamos:
                if len(buffer) > 2 * FRAME_LEN:
                    buffer = buffer[-FRAME_LEN:]
                # Procesar si hay datos suficientes
                while len(buffer) >= FRAME_LEN:
                    if buffer[0] == START_BYTE:
                        frame = buffer[:FRAME_LEN]
                        buffer = buffer[FRAME_LEN:]
                        try:
                            data = parse_frame(frame)
                            return data
                        except Exception as e:
                            print("Error parseando frame:", e)
                    else:
                        buffer = buffer[1:]
        time.sleep(0.05)


def registrar_datos_estacion(datos, ahora):

    fecha_ahora = "{:04d}/{:02d}/{:02d} {:02d}:{:02d}:{:02d}".format(*ahora[:6])


    # Valores leidos o 0/default
    direccion_viento = datos.get("wind_dir_deg", None)
    velocidad_viento = datos.get("wind_speed_m/s", None)
    racha_viento = datos.get("gust_speed_m/s", None)
    temperatura = datos.get("temperature_C", None)
    humedad = datos.get("humidity_%", None)
    presion = datos.get("pressure_hPa", None)
    lluvia_total = datos.get("rain_mm", None)
    radiacion_uv = datos.get("uv_index", None)
    iluminacion = datos.get("light_lux", None)
    bateria_baja = datos.get("low_battery", None)

    # Inicialización por defecto para evitar variables sin definir
    temperatura_max = temperatura
    temperatura_min = temperatura
    racha_max = racha_viento
    lluvia = 0
    lluvia_dia = 0
    lluvia_mes = 0
    lluvia_anual = 0

    archivo = CODI_ESTACIO+'_registros.csv'
    escribir_encabezado = archivo not in os.listdir()

    anyo_ant, mes_ant, dia_ant = ahora[0], ahora[1], ahora[2]

    if not escribir_encabezado:
        try:
            with open(archivo, 'r') as f:
                lineas = f.readlines()
            if len(lineas) > 1:
                ultima_linea = lineas[-1].strip()
                campos = ultima_linea.split(',')
                
                temp_max_ant = float(campos[3])
                temp_min_ant = float(campos[4])
                racha_ant = float(campos[9])
                lluvia_total_ant = float(campos[15])
                lluvia_dia_ant = float(campos[12])
                lluvia_mes_ant = float(campos[13])
                lluvia_anual_ant = float(campos[14])

                temperatura_max = max(temperatura, temp_max_ant)
                temperatura_min = min(temperatura, temp_min_ant)
                racha_max = max(racha_viento, racha_ant)

                lluvia = max(0, lluvia_total - lluvia_total_ant)
                lluvia_dia = lluvia_dia_ant + lluvia
                lluvia_mes = lluvia_mes_ant + lluvia
                lluvia_anual = lluvia_anual_ant + lluvia

                fecha_ultima = campos[1]
                anyo_ant = int(fecha_ultima[0:4])
                mes_ant = int(fecha_ultima[5:7])
                dia_ant = int(fecha_ultima[8:10])
        except Exception as e:
            print("Error leyendo última línea:", e)

    # Reseteo de acumulados si cambió fecha
    if ahora[0] != anyo_ant:
        lluvia_anual = 0
    if ahora[1] != mes_ant:
        lluvia_mes = 0
    if ahora[2] != dia_ant:
        lluvia_dia = 0
        racha_max = 0
        temperatura_max = temperatura
        temperatura_min = temperatura

    with open(archivo, 'a') as f:
        if escribir_encabezado:
            encabezado = ("estacion,data,temp,temp_max,temp_min,humedad,presion,viento,"
                          "direccion,racha,gs,lluvia,lluvia_dia,lluvia_mes,lluvia_anual,lluvia_total,uv,luz,bateria_baja")
            f.write(encabezado+"\n")

        linea = "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}".format(
            CODI_ESTACIO, fecha_ahora, temperatura, temperatura_max, temperatura_min, humedad, presion,
            velocidad_viento, direccion_viento, racha_max, racha_viento, lluvia, lluvia_dia,
            lluvia_mes, lluvia_anual, lluvia_total, radiacion_uv, iluminacion, bateria_baja
        )
        f.write(linea+"\n")

        salida = (
            f"code={CODI_ESTACIO} "
            f"date={fecha_ahora} "
            f"tmpºC={temperatura} "
            f"tmp_maxºC={temperatura_max} "
            f"tmp_minºC={temperatura_min} "
            f"hr={humedad} "
            f"pres={presion} "
            f"w_speed={velocidad_viento} "
            f"w_dir={direccion_viento} "
            f"gust_max={racha_max} "
            f"gust={racha_viento} "
            f"prec={lluvia} "
            f"prec_dly={lluvia_dia} "
            f"prec_mnth={lluvia_mes} "
            f"prec_year={lluvia_anual} "
            f"prec_tot={lluvia_total} "
            f"uv={radiacion_uv} "
            f"lux={iluminacion} "
            f"low_bat={bateria_baja} "
        )
        print(salida)
        gc.collect()  # Liberar memoria después de escribir


def generar_historico(intervalo):
    nombre_entrada = CODI_ESTACIO+'_registros.csv'
    nombre_salida = CODI_ESTACIO+'_historico.csv'
    archivo_ultimo = 'ultima_fecha.txt'

    def archivo_existe(nombre):
        try:
            os.stat(nombre)
            return True
        except:
            return False

    if not archivo_existe(nombre_salida):
        encabezado = ("estacion,data,temp,temp_max,temp_min,humedad,presion,viento,"
                      "direccion,racha,gs,lluvia,lluvia_dia,lluvia_mes,lluvia_anual,lluvia_total,uv,luz,bateria_baja\n")
        with open(nombre_salida, 'w') as f:
            f.write(encabezado)

    def truncar_a_5_minutos(fecha_hora_str, intervalo):
        anio = int(fecha_hora_str[0:4])
        mes = int(fecha_hora_str[5:7])
        dia = int(fecha_hora_str[8:10])
        hora = int(fecha_hora_str[11:13])
        minuto = int(fecha_hora_str[14:16])
        minuto_trunc = (minuto // intervalo) * intervalo
        return (anio, mes, dia, hora, minuto_trunc)

    def grupo_a_str(grupo):
        return "{:04d}/{:02d}/{:02d} {:02d}:{:02d}:00".format(*grupo)

    def promedio(lista):
        if not lista:
            return 0
        return sum(lista) / len(lista)

    def seguro_float(valor):
        try:
            return float(valor)
        except:
            return 0.0

    def seguro_int(valor):
        try:
            return int(valor)
        except:
            return 0

    # Leer último grupo procesado
    ultimo_grupo = None
    if archivo_existe(archivo_ultimo):
        try:
            with open(archivo_ultimo, 'r') as f:
                partes = f.read().strip().split(',')
                ultimo_grupo = tuple(map(int, partes))
        except:
            pass

    try:
        with open(nombre_entrada, 'r') as f_entrada:
            f_salida = open(nombre_salida, 'a')

            encabezado = f_entrada.readline()  # Ignorar encabezado

            grupo_actual = None
            datos_grupo = {
                "estacion": "",
                "temp": [],
                "temp_max": [],
                "temp_min": [],
                "humedad": [],
                "presion": [],
                "viento": [],
                "direccion": "",
                "racha": 0.0,
                "gs": [],
                "lluvia": [],
                "lluvia_dia": 0.0,
                "lluvia_mes": 0.0,
                "lluvia_anual": 0.0,
                "lluvia_total": 0.0,
                "uv": [],
                "luz": [],
                "bateria_baja": 0
            }

            def escribir_grupo():
                if not datos_grupo["temp"]:
                    return
                linea_out = "{},{},{:.1f},{:.1f},{:.1f},{:.1f},{:.2f},{:.2f},{},{:.2f},{:.2f},{:.2f},{:.2f},{:.2f},{:.2f},{:.2f},{},{},{}\n".format(
                    datos_grupo["estacion"],
                    grupo_a_str(grupo_actual),
                    promedio(datos_grupo["temp"]),
                    max(datos_grupo["temp_max"]),
                    min(datos_grupo["temp_min"]),
                    promedio(datos_grupo["humedad"]),
                    promedio(datos_grupo["presion"]),
                    promedio(datos_grupo["viento"]),
                    datos_grupo["direccion"],
                    datos_grupo["racha"],
                    max(datos_grupo["gs"]),
                    sum(datos_grupo["lluvia"]),
                    datos_grupo["lluvia_dia"],
                    datos_grupo["lluvia_mes"],
                    datos_grupo["lluvia_anual"],
                    datos_grupo["lluvia_total"],
                    promedio(datos_grupo["uv"]),
                    promedio(datos_grupo["luz"]),
                    datos_grupo["bateria_baja"]
                )
                f_salida.write(linea_out)

                with open(archivo_ultimo, 'w') as f_ult:
                    f_ult.write(','.join(map(str, grupo_actual)))

            for linea in f_entrada:
                campos = linea.strip().split(',')
                if len(campos) < 19:
                    continue

                grupo = truncar_a_5_minutos(campos[1], intervalo)

                if ultimo_grupo and grupo <= ultimo_grupo:
                    continue

                if grupo_actual is None:
                    grupo_actual = grupo

                if grupo != grupo_actual:
                    escribir_grupo()
                    grupo_actual = grupo
                    datos_grupo = {
                        "estacion": "",
                        "temp": [],
                        "temp_max": [],
                        "temp_min": [],
                        "humedad": [],
                        "presion": [],
                        "viento": [],
                        "direccion": "",
                        "racha": 0.0,
                        "gs": [],
                        "lluvia": [],
                        "lluvia_dia": 0.0,
                        "lluvia_mes": 0.0,
                        "lluvia_anual": 0.0,
                        "lluvia_total": 0.0,
                        "uv": [],
                        "luz": [],
                        "bateria_baja": 0
                    }

                datos_grupo["estacion"] = campos[0]
                datos_grupo["temp"].append(seguro_float(campos[2]))
                datos_grupo["temp_max"].append(seguro_float(campos[3]))
                datos_grupo["temp_min"].append(seguro_float(campos[4]))
                datos_grupo["humedad"].append(seguro_float(campos[5]))
                datos_grupo["presion"].append(seguro_float(campos[6]))
                datos_grupo["viento"].append(seguro_float(campos[7]))
                datos_grupo["direccion"] = campos[8]
                datos_grupo["racha"] = seguro_float(campos[9])
                datos_grupo["gs"].append(seguro_float(campos[10]))
                datos_grupo["lluvia"].append(seguro_float(campos[11]))
                datos_grupo["lluvia_dia"] = seguro_float(campos[12])
                datos_grupo["lluvia_mes"] = seguro_float(campos[13])
                datos_grupo["lluvia_anual"] = seguro_float(campos[14])
                datos_grupo["lluvia_total"] = seguro_float(campos[15])
                datos_grupo["uv"].append(seguro_float(campos[16]))
                datos_grupo["luz"].append(seguro_float(campos[17]))
                datos_grupo["bateria_baja"] = seguro_int(campos[18])

            escribir_grupo()  # último grupo

            f_salida.close()
            gc.collect()

    except Exception as e:
        print("Error generando CSV histórico:", e)


def limitar_lineas_csv(archivo, max_lineas):
    try:
        gc.collect()

        # Paso 1: contar cuántas líneas de datos hay (excluye la cabecera)
        total_lineas = 0
        with open(archivo, 'r') as f:
            _ = f.readline()  # Saltar cabecera
            while f.readline():
                total_lineas += 1

        # Si hay pocas líneas, no hacemos nada
        if total_lineas <= max_lineas:
            return

        # Paso 2: copiar cabecera + últimas max_lineas a archivo temporal
        temp_archivo = archivo + '.tmp'
        with open(archivo, 'r') as f_origen, open(temp_archivo, 'w') as f_destino:
            cabecera = f_origen.readline()
            f_destino.write(cabecera)

            # Saltar líneas viejas
            saltar = total_lineas - max_lineas
            for _ in range(saltar):
                f_origen.readline()

            # Copiar solo las últimas líneas
            while True:
                linea = f_origen.readline()
                if not linea:
                    break
                f_destino.write(linea)

        # Paso 3: reemplazar archivo original
        os.remove(archivo)
        os.rename(temp_archivo, archivo)

        gc.collect()

    except Exception as e:
        print("Error limitando archivo '{}': {}".format(archivo, e))


def main():

    print(20 * "_")
    print("Configurando frecuencia CPU...")
    freq(80_000_000)
    print("Frecuencia configurada a " + str(freq()) + " Hz")

    fs = os.statvfs('/')
    total = fs[0] * fs[2] / 1024 / 1024  # Total MB
    free = fs[0] * fs[3] / 1024 / 1024   # Libre MB
    print("Total: {:.2f} MB, Libre: {:.2f} MB".format(total, free))

    try:
        wlan, ahora = conectar_wifi(SSID, PASSWORD)
    except Exception as e:
        print("Error conexión WiFi:", e)
        time.sleep(10)
        reset()
    print("\n")
    

    contador = 1
    while True:
        try:
            contador = contador -1 
            print("#" * 20)
            print("* Limpiando histórico.csv...")
            limitar_lineas_csv(CODI_ESTACIO+'_historico.csv', 864) # 864 = 3 días de datos a 288 registros por día (cincominutales)

            print("* Limpiando registros.csv...")
            limitar_lineas_csv(CODI_ESTACIO+'_registros.csv', 100) # 100 = 100 registros recientes

            wlan,ahora = conectar_wifi(SSID, PASSWORD)
            print("* Conectado a Wi-Fi:", wlan.ifconfig()[0])

            print("* Datos leídos: ")
            datos_estacion = leer_estacion()

            print("* Generando registro...")
            registrar_datos_estacion(datos_estacion, ahora)

            print("* Generando histórico...")
            generar_historico(INTERVALO)

            if contador < 1:
                print("* Enviando CSVs al servidor...")
                enviar_csv_al_servidor()
                print("* CSVs enviados correctamente.")
                contador = 40 # Reiniciar contador

            wlan.active(False)  # Desactivar Wi-Fi para ahorrar energía

            heap_libre_bytes = gc.mem_free()
            heap_libre_kb = heap_libre_bytes / 1024
            print("Heap libre: {:.2f} KB".format(heap_libre_kb))

        except Exception as e:
            print("Error general:", e)
            reset()
            
        time.sleep(0.1) # Esperar medio segundo entre lecturas
        lightsleep(10000) # Dormir 14 segundos (ajustar según necesidad)



if __name__ == "__main__":
    time.sleep(5)  # Esperar a que todo se estabilice
    main()
