import os
import discord
from discord import app_commands
import requests

# =================== CONFIGURAÇÕES (VIA VARIÁVEIS DE AMBIENTE) ===================
BOT_TOKEN_DISCORD = os.getenv("BOT_TOKEN_DISCORD", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GIST_ID = os.getenv("GIST_ID", "b0563a8ebea4795875ee3efbcbf2c7fc")

# Roblox Open Cloud (MessagingService)
ROBLOX_API_KEY = os.getenv("ROBLOX_API_KEY", "")
UNIVERSE_ID = os.getenv("UNIVERSE_ID", "SEU_UNIVERSE_ID")
TOPICO_KICK = "KickWhitelist"

# IDs do Discord autorizados a usar os comandos
ADMINS_DISCORD = {
    1573477721013620842,
}

# Opcional: coloque o ID do seu servidor para atualizar os comandos na hora (ou deixe None)
GUILD_ID = 1572064619625844876
# =================================================================================


class MeuBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()


bot = MeuBot()


@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user}")


def tem_permissao(interaction: discord.Interaction) -> bool:
    return interaction.user.id in ADMINS_DISCORD


def pegar_id_roblox(nick: str):
    url = "https://users.roblox.com/v1/usernames/users"
    try:
        resp = requests.post(
            url,
            json={"usernames": [nick], "excludeBannedUsers": False},
            timeout=10,
        )
        resp.raise_for_status()
        res = resp.json()
    except requests.RequestException:
        return None

    dados = res.get("data", [])
    if dados:
        return str(dados[0]["id"])
    return None


def pegar_nicks_por_ids(lista_ids):
    if not lista_ids:
        return {}
    url = "https://users.roblox.com/v1/users"
    ids_int = [int(i) for i in lista_ids if i.isdigit() and i != "0"]
    if not ids_int:
        return {}

    mapa_nicks = {}
    for inicio in range(0, len(ids_int), 100):
        lote = ids_int[inicio : inicio + 100]
        try:
            resp = requests.post(
                url,
                json={"userIds": lote, "excludeBannedUsers": False},
                timeout=10,
            )
            resp.raise_for_status()
            for usuario in resp.json().get("data", []):
                mapa_nicks[str(usuario["id"])] = usuario["name"]
        except requests.RequestException:
            continue
    return mapa_nicks


def obter_gist():
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    gist_url = f"https://api.github.com/gists/{GIST_ID}"
    try:
        resposta = requests.get(gist_url, headers=headers, timeout=10)
        if resposta.status_code != 200:
            return None, gist_url, headers
        return resposta.json(), gist_url, headers
    except requests.RequestException:
        return None, gist_url, headers


def expulsar_no_roblox(uid: str) -> bool:
    if (
        not ROBLOX_API_KEY
        or ROBLOX_API_KEY.startswith("SUA_")
        or not UNIVERSE_ID
        or UNIVERSE_ID.startswith("SEU_")
    ):
        return False

    url = f"https://apis.roblox.com/messaging-service/v1/universes/{UNIVERSE_ID}/topics/{TOPICO_KICK}"
    headers = {
        "x-api-key": ROBLOX_API_KEY,
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(
            url,
            json={"message": str(uid)},
            headers=headers,
            timeout=10,
        )
        return resp.status_code in (200, 204)
    except requests.RequestException:
        return False


@bot.tree.command(name="permissao", description="Libera acesso ao BK-LITE pelo Nick do Roblox")
@app_commands.describe(nick="Nick exato do jogador no Roblox")
async def permissao(interaction: discord.Interaction, nick: str):
    if not tem_permissao(interaction):
        await interaction.response.send_message(
            "Você não tem permissão para usar este comando!",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    uid = pegar_id_roblox(nick.strip())
    if not uid:
        await interaction.followup.send(f"Nick '{nick}' não encontrado no Roblox.", ephemeral=True)
        return

    gist_data, gist_url, headers = obter_gist()
    if not gist_data or not gist_data.get("files"):
        await interaction.followup.send("Erro ao acessar o GitHub. Verifique o Token e o Gist ID.", ephemeral=True)
        return

    filename = next(iter(gist_data["files"].keys()))
    conteudo_atual = gist_data["files"][filename].get("content") or ""
    linhas = [linha.strip() for linha in conteudo_atual.splitlines() if linha.strip()]

    if uid in linhas:
        await interaction.followup.send("⚠️ O usuário já está autorizado.", ephemeral=True)
        return

    linhas.append(uid)
    novo_conteudo = "\n".join(linhas) + "\n"
    patch_data = {"files": {filename: {"content": novo_conteudo}}}

    try:
        patch_resp = requests.patch(gist_url, json=patch_data, headers=headers, timeout=10)
    except requests.RequestException:
        patch_resp = None

    if patch_resp and patch_resp.status_code == 200:
        await interaction.followup.send(f"✅ Acesso liberado para **{nick}** (ID: `{uid}`)!", ephemeral=False)
    else:
        await interaction.followup.send("Erro ao atualizar a Whitelist no GitHub.", ephemeral=True)


@bot.tree.command(name="lista", description="Mostra todos os jogadores autorizados na Whitelist")
async def lista(interaction: discord.Interaction):
    if not tem_permissao(interaction):
        await interaction.response.send_message(
            "Você não tem permissão para usar este comando!",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    gist_data, _, _ = obter_gist()
    if not gist_data or not gist_data.get("files"):
        await interaction.followup.send("Erro ao acessar o Gist no GitHub.", ephemeral=True)
        return

    filename = next(iter(gist_data["files"].keys()))
    conteudo_atual = gist_data["files"][filename].get("content") or ""
    linhas = [
        linha.strip()
        for linha in conteudo_atual.splitlines()
        if linha.strip() and linha.strip() != "0"
    ]

    if not linhas:
        await interaction.followup.send("A Whitelist está vazia no momento.", ephemeral=True)
        return

    mapa_nicks = pegar_nicks_por_ids(linhas)
    linhas_formatadas = [
        f"{idx}. **{mapa_nicks.get(uid, 'Nick desconhecido')}** - ID: `{uid}`"
        for idx, uid in enumerate(linhas, start=1)
    ]

    blocos = []
    atual = ""
    for item in linhas_formatadas:
        if len(atual) + len(item) + 1 > 3900:
            blocos.append(atual)
            atual = item
        else:
            atual = f"{atual}\n{item}" if atual else item
    if atual:
        blocos.append(atual)

    for i, bloco in enumerate(blocos):
        embed = discord.Embed(
            title="Whitelist Ativa - BK-LITE" if i == 0 else f"Whitelist Ativa - BK-LITE (Parte {i + 1})",
            description=bloco,
            color=discord.Color.from_rgb(255, 0, 0),
        )
        embed.set_footer(text=f"Total de usuários autorizados: {len(linhas)}")
        await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="remover", description="Remove um jogador da Whitelist pelo Nick e expulsa do jogo")
@app_commands.describe(nick="Nick exato do jogador no Roblox")
async def remover(interaction: discord.Interaction, nick: str):
    if not tem_permissao(interaction):
        await interaction.response.send_message(
            "Você não tem permissão para usar este comando!",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    uid = pegar_id_roblox(nick.strip())
    if not uid:
        await interaction.followup.send(f"Nick '{nick}' não encontrado no Roblox.", ephemeral=True)
        return

    gist_data, gist_url, headers = obter_gist()
    if not gist_data or not gist_data.get("files"):
        await interaction.followup.send("Erro ao acessar o GitHub. Verifique o Token.", ephemeral=True)
        return

    filename = next(iter(gist_data["files"].keys()))
    conteudo_atual = gist_data["files"][filename].get("content") or ""
    linhas = [linha.strip() for linha in conteudo_atual.splitlines() if linha.strip()]

    if uid not in linhas:
        await interaction.followup.send(f"O nick '{nick}' (ID: `{uid}`) não está na Whitelist.", ephemeral=True)
        return

    linhas = [linha for linha in linhas if linha != uid]
    novo_conteudo = "\n".join(linhas) + ("\n" if linhas else "")
    patch_data = {"files": {filename: {"content": novo_conteudo}}}

    try:
        patch_resp = requests.patch(gist_url, json=patch_data, headers=headers, timeout=10)
    except requests.RequestException:
        patch_resp = None

    if not patch_resp or patch_resp.status_code != 200:
        await interaction.followup.send("Erro ao atualizar a Whitelist no GitHub.", ephemeral=True)
        return

    kick_enviado = expulsar_no_roblox(uid)
    status_kick = (
        "sinal de expulsão enviado ao Roblox."
        if kick_enviado
        else "aviso: não foi possível enviar o sinal via Open Cloud (verifique API Key e Universe ID)."
    )
    await interaction.followup.send(
        f"🗑️ Acesso removido para **{nick}** (ID: `{uid}`) — {status_kick}",
        ephemeral=False,
    )


if __name__ == "__main__":
    if not BOT_TOKEN_DISCORD or BOT_TOKEN_DISCORD.startswith("COLE_"):
        raise RuntimeError("Defina BOT_TOKEN_DISCORD antes de iniciar o bot.")
    bot.run(BOT_TOKEN_DISCORD)
