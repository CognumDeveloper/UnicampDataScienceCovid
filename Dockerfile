FROM python:3.14-slim

WORKDIR /app

COPY . .

RUN pip install -r requirements.txt

# Porta do Streamlit
EXPOSE 8501

CMD ["bash"]