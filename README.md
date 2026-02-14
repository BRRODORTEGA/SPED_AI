# BI SPED Fiscal – MVP

Siga estes passos **um de cada vez** no terminal (PowerShell ou CMD).

## 1. Abrir o terminal na pasta do projeto

No Cursor: **Terminal → Novo Terminal** (ou `Ctrl+'`).

Ou no Windows: abra o CMD ou PowerShell, depois:

```cmd
cd "c:\Users\rodri\OneDrive\99.COMPARTILHADAS\IDEIAS AI\06. SPED FISCAL - GIT"
```

## 2. Instalar as dependências (comando 1)

Use **apenas um** destes, dependendo de como o Python está instalado:

```cmd
pip install -r requirements.txt
```

Se der erro *"pip não é reconhecido"*, tente:

```cmd
python -m pip install -r requirements.txt
```

Ou, no Windows com Python Launcher:

```cmd
py -m pip install -r requirements.txt
```

**Importante:** são dois comandos diferentes. Não escreva tudo em uma linha junto (ex.: `requirements.txtstreamlit` está errado).

## 3. Subir o site (comando 2)

Depois que a instalação terminar, rode:

```cmd
streamlit run app.py
```

Se der *"streamlit não é reconhecido"*, tente:

```cmd
python -m streamlit run app.py
```

ou:

```cmd
py -m streamlit run app.py
```

O navegador deve abrir em **http://localhost:8501**.  
Envie um ou mais arquivos .txt do SPED Fiscal na barra lateral e use os filtros e abas.

---

## Se o Python não for encontrado

- Instale o Python em [python.org](https://www.python.org/downloads/) e marque **“Add Python to PATH”**.
**Ou use o caminho completo do Python (um comando por vez no PowerShell):**

```powershell
& "C:\Users\rodri\AppData\Local\Programs\Python\Python314\python.exe" -m pip install -r requirements.txt
```
depois:
```powershell
& "C:\Users\rodri\AppData\Local\Programs\Python\Python314\python.exe" -m streamlit run app.py
```

Ou dê dois cliques em **rodar_app.bat** — ele usa esse Python automaticamente.

- Anaconda: use o **Anaconda Prompt** e rode `pip install -r requirements.txt` e `streamlit run app.py`.
