# Sistema Gerenciador de Salas — Protótipo Flask (Equipe 04)

Protótipo funcional construído a partir dos documentos **P2 (Documento de Requisitos de Software)** e **P3 (Modelo de Análise e Projeto em UML)**.

## Como executar

1. Ative o ambiente virtual e instale as dependências (se ainda não estiverem instaladas):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Inicie o servidor Flask:
   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```
3. Acesse no navegador: `http://127.0.0.1:5000`

## Como rodar os testes automatizados

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Credenciais de demonstração (senha padrão: `1234`)

- **Mantenedor:** `mantenedor`
- **Coordenador:** `coord.victor`
- **Monitor (Setor 01):** `monitor.ana`
- **Monitor (Setor 02):** `monitor.lucas`
- **Professor:** `prof.carlos`
