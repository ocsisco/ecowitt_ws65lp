import pandas as pd
import numpy as np
from datetime import datetime

def punto_rocio(temp, humedad):
    a, b = 17.27, 237.7
    alpha = ((a * temp) / (b + temp)) + np.log(humedad / 100.0)
    return (b * alpha) / (a - alpha)

def indice_calor(temp, humedad):
    if temp < 26:
        return temp
    t = temp
    rh = humedad
    return -8.784695 + 1.61139411*t + 2.338549*rh - 0.14611605*t*rh - 0.01230809*(t**2) - 0.01642482*(rh**2) + 0.00221173*(t**2)*rh + 0.00072546*t*(rh**2) - 0.00000358*(t**2)*(rh**2)

def densidad_aire(temp, presion, humedad):
    temp_k = temp + 273.15
    presion_pa = presion * 100
    e = humedad / 100 * 6.112 * np.exp(17.67 * temp / (temp + 243.5)) * 100
    rd = 287.05
    rv = 461.495
    return (presion_pa - e) / (rd * temp_k) + (e / (rv * temp_k))

def emc(temp, humedad):
    rh = humedad
    t = temp
    return (330 + 0.452 * rh + 0.00415 * rh**2 - 0.0045 * t * rh) / 100

def direccion_grados_a_cardinal(grados):
    # No se usará, se mantiene por compatibilidad
    return ""

def convertir_csv_a_txt(input_csv, output_txt):
    df = pd.read_csv(input_csv, parse_dates=['data'])

    with open(output_txt, 'w', encoding='utf-8') as f:
        # Línea de cabecera 1
        f.write("                 Temp.  Temp.  Temp.  Hum.   Pto.   Vel.   Dir.   Rec.  Vel.  Dir.  Sens.   Ind.   Ind.                  Int.  Grad.D. Grad.D.  Temp.  Hum.  Rocío  In.Cal.  EMC     Dens.    Muest   Tx   Recep.  Int.\n")
        # Línea de cabecera 2
        f.write("  Date    Time    Ext.   Máx.   Mín.  Ext.  Rocío Viento Viento Viento  Máx.  Max.  Term.  Calor   THW    Bar   Lluvia  Lluvia  Calor    Frío    Int.  Int.   Int.   Int.    Int.  Int.Aire  Viento Viento   ISS   Arc.\n")
        # Línea separadora
        f.write("-" * 168 + "\n")

        for _, row in df.iterrows():
            fecha = pd.to_datetime(row['data'])
            date_str = fecha.strftime('%d/%m/%y')
            time_str = fecha.strftime('%-H:%M').rjust(6)

            temp = row['temp']
            temp_max = row['temp_max']
            temp_min = row['temp_min']
            hum = row['humedad']
            pres = row['presion']
            viento = row['viento']
            direccion = row['direccion']
            racha = row['racha']
            lluvia = row['lluvia']

            rocio = punto_rocio(temp, hum)
            sens_termica = temp
            ind_calor = indice_calor(temp, hum)
            thw = (temp + ind_calor) / 2
            emc_val = emc(temp, hum)
            dens = densidad_aire(temp, pres, hum)

            # Formato exacto y alineado
            f.write(f"{date_str:<10}{time_str:>6} "
                    f"{temp:6.1f} {temp_max:6.1f} {temp_min:6.1f} "
                    f"{hum:5.0f} {rocio:6.1f} "
                    f"{viento:6.1f} {direccion:6.0f} {(viento/3.6):6.2f} "
                    f"{racha:6.1f} {direccion:6.0f} "
                    f"{sens_termica:6.1f} {ind_calor:6.1f} {thw:6.1f} "
                    f"{pres:7.1f} {lluvia:6.2f} "
                    f"{0.0:6.1f} {0.005:8.3f} {0.000:7.3f} "
                    f"{30.1:6.1f} {50:5.0f} "
                    f"{rocio:6.1f} {ind_calor:6.1f} {emc_val:7.2f} {dens:8.4f} "
                    f"{222:7} {1:5} {97.4:8.1f} {10:5}\n")

    print(f"Archivo '{output_txt}' generado correctamente y con alineación tipo NOAA.")

if __name__ == "__main__":
    input_csv = 'servidor/received_historico.csv'
    output_txt = 'servidor/prueba.txt'
    convertir_csv_a_txt(input_csv, output_txt)
    print("Conversión completada.")