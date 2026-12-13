"""Gera as páginas do blog a partir dos posts em markdown.

Estrutura (URLs sem .html; cada página é um index.html dentro da sua pasta):

    achados/<slug>/index.md     ->  /achados/<slug>/
    pesquisas/<slug>/index.md   ->  /pesquisas/<slug>/
    (gerado)                    ->  /tags/  e  /tags/<tag>/

Cada index.md começa com um cabeçalho:

    ---
    titulo: Título do post
    data: 2026-12-12
    resumo: Uma frase para as listagens.
    tags: web, xss
    tipo: vulnerabilidade    (só em achados: vulnerabilidade | ameaça)
    rascunho: sim            (opcional; o post não é publicado)
    spoiler: sim             (opcional; publica só uma prévia: resumo + tópicos do post, sem o texto)
    ---

Imagens ficam na mesma pasta do post e são referenciadas pelo nome (ex.: ![alt](print.png)).

Gera: o index.html de cada post, o índice de cada seção, as páginas de tags, a home (/index.html)
e /projetos/ (a partir da lista PROJETOS; miniaturas em /assets/img/projetos/<slug>.webp, 800x450).
A pasta /tags/ é apagada e recriada a cada execução. /sobre/ e /projetos/opencti/ são escritas à mão.

Uso: python builder.py   (requer: pip install markdown)
"""
import html
import os
import re
import shutil
import sys
import unicodedata
from datetime import date

import markdown

RAIZ = os.path.dirname(os.path.abspath(__file__))
AUTOR = 't1lt45'
ANO = date.today().year
PALAVRAS_POR_MINUTO = 200
RECENTES_NA_HOME = 6
MAX_RELACIONADOS = 5

SECOES = {
    'achados': {
        'titulo': 'Achados',
        'descricao': 'Reports de coisas encontradas: falhas em sistemas e ameaças vistas em campo. '
                     'O que foi visto, como funciona e como se proteger.',
        'tipos': {
            'vulnerabilidade': {
                'titulo': 'Vulnerabilidades',
                'descricao': 'Bug bounty, pentest e disclosure: falhas que eu encontrei em sistemas.',
            },
            'ameaça': {
                'titulo': 'Ameaças',
                'descricao': 'Phishing, golpes e malware encontrados em campo: análise, IoCs e defesa.',
            },
        },
    },
    'pesquisas': {
        'titulo': 'Pesquisas & Estudos',
        'descricao': 'Notas de estudo, laboratórios e pesquisas sobre técnicas ofensivas e defensivas.',
    },
}

# /projetos/: um grupo por time, na ordem abaixo; cada projeto vira um card.
TIMES = {
    'red': {'titulo': 'Red Team', 'descricao': 'Ofensivo: recon e automação para bug bounty e pentest.'},
    'blue': {'titulo': 'Blue Team', 'descricao': 'Defensivo: resposta a incidentes e threat intel.'},
    'utilitarios': {'titulo': 'Utilitários', 'descricao': 'Ferramentas de apoio: escrever, documentar e publicar.'},
}

# links: (rótulo, url); o primeiro também é o destino da miniatura. versao é opcional.
PROJETOS = [
    {
        'slug': 'bugsniff', 'time': 'red', 'nome': 'BugSniff', 'sub': 'domain recon',
        'tipo': 'cli', 'versao': 'v2.0', 'stack': ['Python', 'Subfinder', 'httpx', 'Katana'],
        'descricao': 'Automação da fase de recon em bug bounty e pentest: enumera subdomínios em massa, '
                     'valida quais estão ativos e faz o crawling dos hosts confirmados em busca de endpoints.',
        'links': [('preview', '/assets/img/preview.png'), ('código', 'https://github.com/t1lt45/BugSniff')],
    },
    {
        'slug': 'ir-handler', 'time': 'blue', 'nome': 'IR Handler', 'sub': 'incident response toolkit',
        'tipo': 'web app', 'versao': 'v1.2', 'stack': ['HTML', 'CSS', 'JavaScript'],
        'descricao': 'Ferramenta client-side para analistas de SOC, CSIRT e Blue Team estruturarem o raciocínio '
                     'durante a análise de incidentes: playbooks por vetor (phishing, documento, script, executável, '
                     'rede, memória), timeline da investigação e relatório pronto para copiar ou exportar em PDF.',
        'links': [('abrir', '/apps/ir_handler/'), ('código', 'https://github.com/t1lt45/ir_handler')],
    },
    {
        'slug': 'opencti', 'time': 'blue', 'nome': 'OpenCTI', 'sub': 'cyber threat intelligence',
        'tipo': 'plataforma', 'versao': 'deploy', 'stack': ['OpenCTI', 'STIX 2.1'],
        'descricao': 'Deploy da plataforma de CTI que centraliza, correlaciona e contextualiza informações sobre '
                     'ameaças. Amplia a investigação e o enriquecimento de IoCs, transformando dados de inteligência '
                     'em insights acionáveis para os incidentes.',
        'links': [('galeria', '/projetos/opencti/'),
                  ('OpenCTI (open source)', 'https://github.com/opencti-platform/opencti')],
    },
    {
        'slug': 'writeup-studio', 'time': 'utilitarios', 'nome': 'Writeup Studio', 'sub': 'editor do blog',
        'tipo': 'web app', 'versao': 'v1.0', 'stack': ['HTML', 'CSS', 'JavaScript', 'Markdown'],
        'descricao': 'O editor que eu uso para escrever os posts deste blog: modelos de writeup (ameaça, '
                     'vulnerabilidade, pesquisa), prévia com o visual do site, prints colados direto no texto, '
                     'defang de IoCs e checklist antes de publicar. Roda no navegador, sem instalar nada.',
        'links': [('abrir', '/writeups_studio/'), ('código', 'https://github.com/t1lt45/writeups_studio'),
                  ('apoiar', 'https://ko-fi.com/t1lt45')],
    },
]

# Ordem das abas do menu: (pasta, rótulo)
ABAS = [('achados', 'achados'), ('pesquisas', 'pesquisas & estudos'), ('projetos', 'projetos'),
        ('tags', 'tags'), ('sobre', 'sobre')]


def slugify(texto):
    texto = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', texto.lower()).strip('-')


def cabecalho(aba_ativa=None):
    links = []
    for pasta, rotulo in ABAS:
        atual = ' aria-current="page"' if pasta == aba_ativa else ''
        links.append(f'<a href="/{pasta}/"{atual}>{html.escape(rotulo)}</a>')
    return f"""<header class="site-header">
    <a class="site-title" href="/">{AUTOR}</a>
    <p class="site-subtitle">Security Researcher // Purple Team</p>
    <nav class="site-nav">
        {(chr(10) + '        ').join(links)}
    </nav>
</header>"""


def pagina(titulo, corpo, aba_ativa=None, descricao=''):
    titulo_tag = f'{titulo} | {AUTOR}' if titulo else AUTOR
    meta_desc = f'\n    <meta name="description" content="{html.escape(descricao)}">' if descricao else ''
    return f"""<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(titulo_tag)}</title>{meta_desc}
    <link rel="icon" type="image/svg+xml" href="/assets/img/favicon.svg">
    <link rel="stylesheet" href="/assets/css/style.css">
</head>
<body>
{cabecalho(aba_ativa)}

<main>
{corpo}
</main>

<footer>
    <p>© {ANO} {AUTOR}.</p>
</footer>
</body>
</html>
"""


def ler_post(caminho_md, secao):
    with open(caminho_md, encoding='utf-8') as f:
        texto = f.read()

    m = re.match(r'---\r?\n(.*?)\r?\n---\r?\n', texto, re.S)
    if not m:
        sys.exit(f'[ERRO] {caminho_md}: falta o cabeçalho entre "---".')

    meta = {}
    for linha in m.group(1).splitlines():
        if ':' in linha:
            chave, valor = linha.split(':', 1)
            meta[chave.strip().lower()] = valor.strip()

    for obrigatoria in ('titulo', 'data'):
        if not meta.get(obrigatoria):
            sys.exit(f'[ERRO] {caminho_md}: campo "{obrigatoria}" ausente no cabeçalho.')
    try:
        date.fromisoformat(meta['data'])
    except ValueError:
        sys.exit(f'[ERRO] {caminho_md}: data "{meta["data"]}" fora do formato AAAA-MM-DD.')

    tipo = None
    tipos = SECOES[secao].get('tipos')
    if tipos:
        por_slug = {slugify(t): t for t in tipos}
        tipo = por_slug.get(slugify(meta.get('tipo', '')))
        if not tipo:
            sys.exit(f'[ERRO] {caminho_md}: campo "tipo" deve ser um de: {", ".join(tipos)}.')

    tags = []
    for t in meta.get('tags', '').split(','):
        t = t.strip()
        if t and slugify(t) not in {slugify(x) for x in tags}:
            tags.append(t)

    corpo_md = texto[m.end():]
    return {
        'titulo': meta['titulo'],
        'data': meta['data'],
        'resumo': meta.get('resumo', ''),
        'tags': tags,
        'tipo': tipo,
        'rascunho': meta.get('rascunho', '').lower() in ('sim', 'true', '1'),
        'spoiler': meta.get('spoiler', '').lower() in ('sim', 'true', '1'),
        'leitura': max(1, round(len(re.findall(r'\w+', corpo_md)) / PALAVRAS_POR_MINUTO)),
        'html': markdown.markdown(corpo_md, extensions=['fenced_code', 'tables', 'sane_lists']),
    }


def html_tags(tags):
    if not tags:
        return ''
    links = ''.join(f'<a class="tag" href="/tags/{slugify(t)}/">#{html.escape(t)}</a>' for t in tags)
    return f'<span class="tags">{links}</span>'


def html_badges(post, mostrar_secao):
    badges = ''
    if mostrar_secao:
        badges += f'<a class="badge badge-secao" href="/{post["secao"]}/">{post["secao"]}</a>'
    if post['tipo']:
        badges += f'<span class="badge badge-{slugify(post["tipo"])}">{post["tipo"]}</span>'
    if post['spoiler']:
        badges += '<span class="badge badge-em-breve">em breve</span>'
    return badges


def item_lista(post, mostrar_secao=False):
    resumo = f'\n        <p class="post-resumo">{html.escape(post["resumo"])}</p>' if post['resumo'] else ''
    return f"""    <li class="post-item">
        <div class="post-meta"><span class="post-date">{post["data"]}</span>{html_badges(post, mostrar_secao)}{html_tags(post["tags"])}</div>
        <a class="post-link" href="{post["url"]}">{html.escape(post["titulo"])}</a>{resumo}
    </li>"""


def lista_posts(posts, mostrar_secao=False):
    if not posts:
        return '<p class="vazio">Nada publicado por aqui ainda. Em breve.</p>'
    itens = '\n'.join(item_lista(p, mostrar_secao) for p in posts)
    return f'<ul class="post-list">\n{itens}\n</ul>'


def relacionados(post, todos):
    """Outros posts (de qualquer seção) que compartilham tags, os com mais tags em comum primeiro."""
    minhas = {slugify(t) for t in post['tags']}
    pontuados = []
    for outro in todos:
        if outro is post:
            continue
        comuns = len(minhas & {slugify(t) for t in outro['tags']})
        if comuns:
            pontuados.append((comuns, outro['data'], outro))
    pontuados.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [p for _, _, p in pontuados[:MAX_RELACIONADOS]]


def escrever(caminho_rel, conteudo):
    caminho = os.path.join(RAIZ, caminho_rel)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, 'w', encoding='utf-8', newline='\n') as f:
        f.write(conteudo)


def coletar_posts():
    todos = []
    for secao in SECOES:
        pasta_secao = os.path.join(RAIZ, secao)
        if not os.path.isdir(pasta_secao):
            continue
        for slug in sorted(os.listdir(pasta_secao)):
            md = os.path.join(pasta_secao, slug, 'index.md')
            if not os.path.isfile(md):
                continue
            post = ler_post(md, secao)
            if post['rascunho']:
                print(f'  (rascunho, ignorado) {secao}/{slug}')
                continue
            post['secao'] = secao
            post['slug'] = slug
            post['url'] = f'/{secao}/{slug}/'
            todos.append(post)
    todos.sort(key=lambda p: p['data'], reverse=True)
    return todos


def spoiler(post):
    """Prévia de um post ainda em revisão: o resumo e os títulos das seções (h2), sem o texto."""
    topicos = [t for t in re.findall(r'<h2>(.*?)</h2>', post['html']) if t != 'TL;DR']
    itens = ''.join(f'\n        <li>{t}</li>' for t in topicos)
    lista = f'\n    <p>O que vem por aí:</p>\n    <ul>{itens}\n    </ul>' if topicos else ''
    return f"""<p class="spoiler-lead">{html.escape(post["resumo"])}</p>
<div class="spoiler">
    <p class="spoiler-titulo">&gt; em breve</p>
    <p>A análise completa está em revisão e chega aqui em breve.</p>{lista}
</div>"""


def gerar_post(post, todos):
    info = SECOES[post['secao']]
    rel = relacionados(post, todos)
    bloco_rel = ''
    if rel:
        bloco_rel = f"""
<section class="relacionados">
<h2>Relacionados</h2>
{lista_posts(rel, mostrar_secao=True)}
</section>"""
    if post['spoiler']:
        leitura = ''
        conteudo = spoiler(post)
    else:
        leitura = f'<span class="leitura">{post["leitura"]} min de leitura</span>'
        conteudo = post['html']
    corpo = f"""<a class="voltar" href="/{post["secao"]}/">&larr; {info["titulo"].lower()}</a>
<article class="post">
    <header class="post-header">
        <h1>{html.escape(post["titulo"])}</h1>
        <div class="post-meta"><span class="post-date">{post["data"]}</span>{html_badges(post, False)}{leitura}{html_tags(post["tags"])}</div>
    </header>
{conteudo}
</article>{bloco_rel}"""
    escrever(os.path.join(post['secao'], post['slug'], 'index.html'),
             pagina(post['titulo'], corpo, post['secao'], post['resumo']))
    print(f'  {post["url"]}')


def gerar_secao(secao, todos):
    info = SECOES[secao]
    posts = [p for p in todos if p['secao'] == secao]
    if info.get('tipos'):
        grupos = []
        for tipo, t in info['tipos'].items():
            grupos.append(f"""<section class="grupo grupo-{slugify(tipo)}">
<h2>{t["titulo"]}</h2>
<p class="page-desc">{t["descricao"]}</p>
{lista_posts([p for p in posts if p["tipo"] == tipo])}
</section>""")
        lista = '\n\n'.join(grupos)
    else:
        lista = lista_posts(posts)
    corpo = f"""<h1 class="page-title">{info["titulo"]}</h1>
<p class="page-desc">{info["descricao"]}</p>
{lista}"""
    escrever(os.path.join(secao, 'index.html'), pagina(info['titulo'], corpo, secao, info['descricao']))


def gerar_tags(todos):
    pasta_tags = os.path.join(RAIZ, 'tags')
    if os.path.isdir(pasta_tags):
        shutil.rmtree(pasta_tags)

    por_tag = {}  # slug -> (rótulo, [posts])
    for post in todos:
        for t in post['tags']:
            por_tag.setdefault(slugify(t), (t, []))[1].append(post)

    for slug, (rotulo, posts) in por_tag.items():
        corpo = f"""<a class="voltar" href="/tags/">&larr; tags</a>
<h1 class="page-title">#{html.escape(rotulo)}</h1>
<p class="page-desc">{len(posts)} {"post" if len(posts) == 1 else "posts"} com essa tag, em todas as seções.</p>
{lista_posts(posts, mostrar_secao=True)}"""
        escrever(os.path.join('tags', slug, 'index.html'), pagina(f'#{rotulo}', corpo, 'tags'))

    nuvem = ''.join(
        f'<a class="tag-chip" href="/tags/{slug}/">#{html.escape(rotulo)}<span>{len(posts)}</span></a>'
        for slug, (rotulo, posts) in sorted(por_tag.items(), key=lambda x: (-len(x[1][1]), x[0]))
    )
    corpo = f"""<h1 class="page-title">Tags</h1>
<p class="page-desc">Tudo o que foi publicado, ligado por assunto: achados, pesquisas e estudos.</p>
<div class="tag-cloud">{nuvem or '<p class="vazio">Nenhuma tag ainda.</p>'}</div>"""
    escrever(os.path.join('tags', 'index.html'), pagina('Tags', corpo, 'tags'))
    return len(por_tag)


def nova_aba(url):
    """Links externos abrem em outra aba."""
    return ' target="_blank" rel="noopener"' if url.startswith('http') else ''


def card_projeto(p):
    url = p['links'][0][1]
    selos = f'<span class="badge badge-tipo">{html.escape(p["tipo"])}</span>'
    if p.get('versao'):
        selos += f'<span class="badge badge-versao">{html.escape(p["versao"])}</span>'
    links = ''.join(f'<a href="{u}"{nova_aba(u)}>{html.escape(r)}</a>' for r, u in p['links'])
    return f"""    <article class="projeto">
        <a class="projeto-thumb" href="{url}"{nova_aba(url)} tabindex="-1"><img src="/assets/img/projetos/{p["slug"]}.webp" alt="" width="800" height="450" loading="lazy"></a>
        <div class="projeto-corpo">
            <div class="post-meta">{selos}<span class="projeto-stack">{html.escape(" / ".join(p["stack"]))}</span></div>
            <h3>{html.escape(p["nome"])} <span class="projeto-sub">{html.escape(p["sub"])}</span></h3>
            <p>{html.escape(p["descricao"])}</p>
            <nav class="projeto-links">{links}</nav>
        </div>
    </article>"""


def gerar_projetos():
    grupos = []
    for time, t in TIMES.items():
        cards = [card_projeto(p) for p in PROJETOS if p['time'] == time]
        if not cards:
            continue
        itens = '\n'.join(cards)
        grupos.append(f"""<section class="grupo grupo-{time}">
<h2>{t["titulo"]}</h2>
<p class="page-desc">{t["descricao"]}</p>
<div class="projetos-grid">
{itens}
</div>
</section>""")
    lista = '\n\n'.join(grupos)
    corpo = f"""<h1 class="page-title">Projetos</h1>
<p class="page-desc">Apps, utilitários e PoCs (meus frankensteins) para automatizar rotinas, apoiar times internos e explorar vetores de ataque. De scripts simples a aplicações web.</p>
{lista}"""
    escrever(os.path.join('projetos', 'index.html'),
             pagina('Projetos', corpo, 'projetos', 'Apps, ferramentas e PoCs de t1lt45: Red Team, Blue Team e Threat Intel.'))
    return len(PROJETOS)


def gerar_home(todos):
    secoes_html = '\n'.join(
        f'    <a class="secao-card secao-{s}" href="/{s}/"><strong>{i["titulo"]}</strong><span>{i["descricao"]}</span></a>'
        for s, i in SECOES.items()
    )
    corpo = f"""<section class="intro">
    <p>Red Team, Blue Team e o que acontece no meio. Aqui eu documento achados reais, estudos e as ferramentas que construo pelo caminho.</p>
</section>

<section>
<h2>Recentes</h2>
{lista_posts(todos[:RECENTES_NA_HOME], mostrar_secao=True)}
</section>

<section class="secoes">
{secoes_html}
    <a class="secao-card secao-projetos" href="/projetos/"><strong>Projetos</strong><span>Apps, ferramentas e PoCs: Red Team, Blue Team e Threat Intel.</span></a>
</section>"""
    escrever('index.html', pagina('', corpo, None, 'Blog de segurança ofensiva e defensiva de t1lt45.'))


def gerar():
    todos = coletar_posts()
    for post in todos:
        gerar_post(post, todos)
    for secao in SECOES:
        gerar_secao(secao, todos)
    n_tags = gerar_tags(todos)
    gerar_home(todos)
    n_projetos = gerar_projetos()
    print(f'[OK] {len(todos)} posts publicados, {n_tags} tags, {n_projetos} projetos.')


if __name__ == '__main__':
    gerar()
