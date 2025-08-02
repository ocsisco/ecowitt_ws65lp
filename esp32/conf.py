################### Configuración de la estación meteorológica WS65LP ##############################
####################################################################################################

# CONFIGURACION WIFI
# Codigo de la estación meteorológica
CODI_ESTACIO = "codi"
# Nombre de la wi-fi a la que se conecta la estación meteorológica
SSID = 'Camp'  
# Contraseña de la wi-fi a la que se conecta la estación meteorológica
PASSWORD = '651152098'  

# CONFIGURACION SERVIDOR
# Nombre del fichero donde se guardan los datos de la estación meteorológica
URL_SERVIDOR = 'http://217.154.101.101:8001/upload_csv'
# Nombre del usuario del servidor donde se envían los datos
USUARIO_SERVIDOR = 'Francisco'
# Contraseña del usuario del servidor donde se envían los datos
PASSWORD_SERVIDOR = '651152098'

# CONFIGURACION ESTACION
# intervalo de tiempo en el historico
INTERVALO = 5     
# corrección de la lluvia, en mm, para el sensor de lluvia WS65LP, factor de corrección multiplicativo                                              
CORRECCION_PLUVIOMETRO = 1 
# corrección de la veleta, en grados, para el sensor de viento WS65LP, - o + grados, para ajustar la dirección del viento                                     
CORRECCION_VELETA = 0                                           


####################################################################################################
