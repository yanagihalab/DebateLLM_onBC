FROM injectivelabs/injective-core:v1.17.0

COPY cli-entrypoint.sh /usr/local/bin/cli-entrypoint.sh
RUN chmod +x /usr/local/bin/cli-entrypoint.sh

# tini をインストール（Debian/Ubuntu ベースの場合）
RUN apt-get update && apt-get install -y --no-install-recommends tini && \
    rm -rf /var/lib/apt/lists/*

# entrypoint を tini 経由にする
ENTRYPOINT ["tini", "--", "/usr/local/bin/cli-entrypoint.sh"]
