# Imagen base: Python 3.12 en su versión reducida ("slim"), sin herramientas que la API no usa
FROM python:3.12-slim

# Carpeta de trabajo dentro del contenedor
WORKDIR /app

# Primero solo las dependencias: si el código cambia pero requirements.txt no,
# Docker reutiliza esta capa y no vuelve a instalar todo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Después, el código
COPY app/ app/

# El puerto en el que escucha la API (es informativo: se publica con docker run -p)
EXPOSE 8000

# La cadena de conexión NO va aquí: se entrega al correr, con -e MONGODB_URI=... o --env-file .env
# --host 0.0.0.0 permite recibir peticiones desde fuera del contenedor
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
