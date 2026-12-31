# Imagem única dos serviços Python da missão (API, worker, provedor de frete, central, verificador).
FROM python:3.13.18-alpine

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv

# Dependências primeiro, para o cache de camada.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Serviços de apoio vão dentro da imagem. O código da Entregaí (`app/`) é montado pelo Compose.
COPY externo ./externo
COPY central ./central
COPY verificador ./verificador
