# Automatize Backup

O **Automatize Backup** é uma aplicação desktop desenvolvida em Python com uma interface gráfica moderna (via `customtkinter`), projetada para automatizar, gerenciar e assegurar o backup de bancos de dados Firebird (`.fdb`).

## Funcionalidades Principais

*   **Backup e Restauração de Bancos Firebird:**
    *   Criação de backups seguros utilizando o utilitário oficial `gbak`.
    *   Validação de corrupção do banco de dados antes de cada backup utilizando o utilitário `gfix`.
    *   Compactação automática do backup final no formato `.zip` para economizar espaço.
    *   Restauração simplificada a partir de arquivos `.gbak` ou `.zip`.
*   **Agendamento Automático (Windows Task Scheduler):**
    *   Configure dias da semana e horários (00:00 às 23:00) para que o backup ocorra de forma totalmente automatizada.
    *   O agendamento é integrado de forma nativa às Tarefas do Windows, executando em segundo plano sem a necessidade da interface gráfica estar aberta.
*   **Retenção de Backups Antigos:**
    *   Configuração do número de dias para retenção de backups locais, excluindo automaticamente os arquivos mais antigos para não lotar o disco rígido.
*   **Upload para Nuvem (Dropbox):**
    *   Integração com a API do Dropbox para envio automático dos backups para a nuvem.
    *   Sistema inteligente que retém apenas as 3 cópias mais recentes de cada empresa/banco no Dropbox, economizando espaço na conta.
*   **Envio Remoto Adicional (SMTP/FTP):**
    *   Envie seus backups diretamente para um e-mail configurado via SMTP ou para um servidor remoto via FTP.
    *   Opção de dividir (fatiar) o arquivo de backup em partes menores (Ex: 5MB, 10MB, 20MB) para contornar limites de tamanho de anexo em e-mails.

## Tecnologias e Bibliotecas Utilizadas

*   **Linguagem:** Python 3
*   **Interface Gráfica:** `customtkinter` (Interface baseada no Tkinter, mas com visual moderno).
*   **Banco de Dados:** `fdb` (Driver Firebird para Python).
*   **Integração Web:** `dropbox` (API oficial do Dropbox para Python).
*   **Automação do Sistema Operacional:** Utilização de `subprocess` e chamadas ao `schtasks` (Agendador de Tarefas do Windows).

## Como Executar o Projeto Localmente

1.  **Clone o repositório ou baixe os arquivos.**
2.  **Crie e ative um ambiente virtual (recomendado):**
    ```bash
    python -m venv venv
    venv\Scripts\activate
    ```
3.  **Instale as dependências:**
    ```bash
    pip install -r requirements.txt
    ```
4.  **Configuração de Variáveis de Ambiente:**
    *   Renomeie o arquivo `.env.example` para `.env` e preencha com as suas credenciais do Dropbox (App Key, App Secret, Refresh Token).
    *   *Nota: O código procura pelo módulo `security.py` (ou `security_template.py`) para gerenciar as senhas de forma segura.*
5.  **Execute a aplicação:**
    ```bash
    python main.py
    ```

## Estrutura do Projeto

*   `main.py`: Arquivo principal contendo a interface gráfica e a lógica principal de interação do usuário.
*   `backup_manager.py`: Módulo responsável pela lógica pesada (validação, chamadas ao `gbak`/`gfix`, integração com Dropbox, retenção local).
*   `remote_sender.py`: Módulo que lida com o particionamento de arquivos e envios remotos via SMTP (E-mail) e FTP.
*   `logger.py`: Simples gerenciador de logs para registrar as atividades de sucesso ou falha da aplicação.
*   `background_job.py`: Script que é chamado pelo Agendador de Tarefas do Windows para executar o backup em segundo plano.
*   `build.py`: Script auxiliar para compilar a aplicação em um executável `.exe` (utilizando o PyInstaller).
*   Arquivos `.spec`: Configurações do PyInstaller para construir as versões BASIC e PRO do executável.

## Notas Adicionais

*   **Versão Basic vs Pro:** O sistema contempla regras para geração de builds "Básicas" (que podem ter o Dropbox desativado) e builds "Pro". Isso é controlado pelas configurações na hora da geração do executável.
*   O aplicativo tenta encontrar automaticamente a instalação do Firebird/SyndPonto para preencher o caminho do `gbak.exe`.

---
Desenvolvido por Wilquer Santos.
