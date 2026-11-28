# GPG sem root em container Debian (arm64) — receita

Cenário: container Debian (ex: trixie) onde `gpg` não está instalado e não há root
(`apt-get install` falha com lock permissão; profile roda como user sem sudo).
O fluxo de criptografia do PDF (arqueologia/ops-artifacts) depende do binário gpg.

## Receita (arm64 / Debian trixie)

1. Baixar os .debs dos binários e libs. Atenção: meta-packages `gnupg`/`gnupg2` são
   `arch=all` e NÃO contêm o binário — baixar os pacotes individuais:

```bash
cd /tmp && mkdir -p gpgx && cd gpgx
apt-get download gnupg-utils gpg dirmngr gpgv \
  libgcrypt20 libgpg-error0 libassuan9 libksba8 libnpth0t64 libreadline8t64
```

   - Debian trixie: `libassuan9` (não `libassuan0`), `libnpth0t64` (não `libnpth0`).
   - Se `apt-get download` der 404 para sufixo `+b3`, listar o pool e pegar o build correto:
     `curl -s http://deb.debian.org/debian/pool/main/g/gnupg2/ | grep -oE 'gpg_[^"]*arm64[^"]*\.deb'`

2. Extrair tudo num diretório (binários em `extracted/usr/bin`, libs em `extracted/usr/lib/<triplet>`):

```bash
for f in *.deb; do dpkg-deb -x "$f" extracted/; done
```

3. Rodar com `LD_LIBRARY_PATH` apontando para as libs extraídas:

```bash
export LD_LIBRARY_PATH=/tmp/gpgx/extracted/usr/lib/aarch64-linux-gnu:/tmp/gpgx/extracted/lib/aarch64-linux-gnu
/tmp/gpgx/extracted/usr/bin/gpg --batch --yes --trust-model always --armor --encrypt \
  --recipient <email> --output relatorio.pdf.asc relatorio.pdf
```

4. Verificação: `gpg --version` → precisa mostrar `gpg (GnuPG) 2.4.x` + `libgcrypt 1.11.0`.

## Pitfalls

- Meta-packages `gnupg`/`gnupg2` são `all` (sem binário) — baixar `gpg`/`gpgv`/`dirmngr`/`gnupg-utils` individuais.
- Nomes de libs mudam entre releases (bullseye: `libassuan0`/`libnpth0`; trixie: `libassuan9`/`libnpth0t64`).
- Sem `LD_LIBRARY_PATH`, o binário falha com `error while loading shared libraries: libgcrypt.so.20`.
- O comando de criptografia pode disparar approval gate do Hermes — informar o usuário e aguardar OK explícito.
