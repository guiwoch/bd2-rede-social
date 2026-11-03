-- Esquema do banco de dados da rede social

-- ================= ENTIDADES FORTES =================

CREATE TABLE Conta (
    handle                  VARCHAR(50) PRIMARY KEY,
    nome_exibicao           VARCHAR(100) NOT NULL,
    email                   VARCHAR(255) NOT NULL UNIQUE,
    senha                   VARCHAR(255) NOT NULL,
    bio                     VARCHAR(280),
    data_criado             DATE NOT NULL DEFAULT CURRENT_DATE,
    tipo_verificacao        VARCHAR(20) DEFAULT 'nenhum'
                            CHECK (tipo_verificacao IN ('nenhum', 'verificado', 'verificado_org')),
    privada                 BOOLEAN NOT NULL DEFAULT FALSE

);

CREATE TABLE Tendencia (
    nome_tendencia       VARCHAR(100) PRIMARY KEY,
    posicao_ranking      INT CHECK (posicao_ranking > 0),
    data_inicio          TIMESTAMP NOT NULL,
    data_fim             TIMESTAMP,
    volume_mencoes       INT NOT NULL DEFAULT 0 CHECK (volume_mencoes >= 0),
    categoria            VARCHAR(50),
    CHECK (data_fim IS NULL OR data_fim > data_inicio)
);

CREATE TABLE Hashtag (
    texto               VARCHAR(140) PRIMARY KEY,
    nome_tendencia      VARCHAR(100),
    FOREIGN KEY (nome_tendencia) REFERENCES Tendencia(nome_tendencia)
        ON DELETE SET NULL
);

CREATE TABLE Tweet (
    id                      INT PRIMARY KEY,
    texto                   TEXT NOT NULL,
    data_publicado          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_curtidas          INT NOT NULL DEFAULT 0 CHECK (total_curtidas >= 0),
    total_reposts           INT NOT NULL DEFAULT 0 CHECK (total_reposts >= 0),
    total_respostas         INT NOT NULL DEFAULT 0 CHECK (total_respostas >= 0),
    conta_handle            VARCHAR(50) NOT NULL,
    conta_fixadora_handle   VARCHAR(50),
    tweet_respondido_id     INT,
    tweet_original_id       INT,
    FOREIGN KEY (conta_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    FOREIGN KEY (conta_fixadora_handle) REFERENCES Conta(handle) ON DELETE SET NULL,
    FOREIGN KEY (tweet_respondido_id) REFERENCES Tweet(id) ON DELETE SET NULL,
    FOREIGN KEY (tweet_original_id) REFERENCES Tweet(id) ON DELETE SET NULL,
    CHECK (NOT (tweet_respondido_id IS NOT NULL AND tweet_original_id IS NOT NULL))
);

-- ================= GENERALIZAÇÃO/ESPECIALIZAÇÃO DE TWEET =================

CREATE TABLE Tweet_Midia (
    tweet_id            INT PRIMARY KEY,
    FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE
);

CREATE TABLE Tweet_Enquete (
    tweet_id            INT PRIMARY KEY,
    data_criacao        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data_expirar        TIMESTAMP NOT NULL,
    texto_enquete       VARCHAR(280),
    FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE,
    CHECK (data_expirar > data_criacao)
);

-- ================= ENTIDADES FRACAS =================

CREATE TABLE Opcao (
    tweet_enquete_id    INT,
    texto_opcao         VARCHAR(100),
    quantidade_votos    INT NOT NULL DEFAULT 0 CHECK (quantidade_votos >= 0),
    posicao             INT NOT NULL CHECK (posicao > 0),
    PRIMARY KEY (tweet_enquete_id, texto_opcao),
    FOREIGN KEY (tweet_enquete_id) REFERENCES Tweet_Enquete(tweet_id) ON DELETE CASCADE
);

CREATE TABLE Imagem (
    tweet_midia_id      INT,

     posicao_no_tweet    INT,
     url                 VARCHAR(255) NOT NULL,
     tamanho_kb          INT CHECK (tamanho_kb > 0),
     resolucao           VARCHAR(20),
     PRIMARY KEY (tweet_midia_id, posicao_no_tweet),
     FOREIGN KEY (tweet_midia_id) REFERENCES Tweet_Midia(tweet_id) ON DELETE CASCADE
);

CREATE TABLE Video (
    tweet_midia_id      INT,
    posicao_no_tweet    INT,
    url                 VARCHAR(255) NOT NULL,
    tamanho_kb          INT CHECK (tamanho_kb > 0),
    duracao_s           INT CHECK (duracao_s > 0),
    PRIMARY KEY (tweet_midia_id, posicao_no_tweet),
    FOREIGN KEY (tweet_midia_id) REFERENCES Tweet_Midia(tweet_id) ON DELETE CASCADE
);

CREATE TABLE Mencao (
    tweet_id            INT,
    texto_hashtag       VARCHAR(140),
    PRIMARY KEY (tweet_id, texto_hashtag),
    FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE,
    FOREIGN KEY (texto_hashtag) REFERENCES Hashtag(texto) ON DELETE CASCADE
);

-- ================= RELACIONAMENTOS N:M =================

CREATE TABLE Segue (
    seguidor_handle     VARCHAR(50),
    seguido_handle      VARCHAR(50),
    PRIMARY KEY (seguidor_handle, seguido_handle),
    FOREIGN KEY (seguidor_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    FOREIGN KEY (seguido_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    CHECK (seguidor_handle <> seguido_handle)
);

CREATE TABLE Bloquea (
    bloqueadora_handle VARCHAR(50),
    bloqueado_handle    VARCHAR(50),
    PRIMARY KEY (bloqueadora_handle, bloqueado_handle),
    FOREIGN KEY (bloqueadora_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    FOREIGN KEY (bloqueado_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    CHECK (bloqueadora_handle <> bloqueado_handle)
);

CREATE TABLE Curte (
    conta_handle        VARCHAR(50),
    tweet_id             INT,
    data_curtida        TIMESTAMP,
    PRIMARY KEY (conta_handle, tweet_id),
    FOREIGN KEY (conta_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE
);

CREATE TABLE Salva (
    conta_handle        VARCHAR(50),
    tweet_id             INT,
    PRIMARY KEY (conta_handle, tweet_id),
    FOREIGN KEY (conta_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
    FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE
);

CREATE TABLE Menciona (

     conta_handle        VARCHAR(50),
     tweet_id             INT,
     PRIMARY KEY (conta_handle, tweet_id),
     FOREIGN KEY (conta_handle) REFERENCES Conta(handle) ON DELETE CASCADE,
     FOREIGN KEY (tweet_id) REFERENCES Tweet(id) ON DELETE CASCADE
);

-- ================= ÍNDICES =================

CREATE INDEX idx_tweet_data ON Tweet (data_publicado);
CREATE INDEX idx_tweet_conta ON Tweet (conta_handle);
CREATE INDEX idx_tweet_respondido ON Tweet (tweet_respondido_id);
CREATE INDEX idx_mencao_hashtag ON Mencao (texto_hashtag);
CREATE INDEX idx_hashtag_tendencia ON Hashtag (nome_tendencia);
CREATE INDEX idx_curte_tweet ON Curte (tweet_id);
CREATE INDEX idx_segue_seguido ON Segue (seguido_handle);

-- ================= VISÕES =================

-- Post com tipo, engajamento e campos de tempo derivados, usados pelas consultas do painel.
CREATE VIEW vw_post AS
SELECT t.id, t.texto, t.data_publicado, t.conta_handle,
       t.total_curtidas, t.total_reposts, t.total_respostas,
       t.total_curtidas + t.total_reposts + t.total_respostas AS engajamento,
       CASE WHEN t.tweet_respondido_id IS NOT NULL THEN 'Resposta'
            WHEN t.tweet_original_id IS NOT NULL THEN 'Citação'
            ELSE 'Original' END AS tipo,
       EXTRACT(ISODOW FROM t.data_publicado)::int AS dia_semana,
       EXTRACT(HOUR FROM t.data_publicado)::int AS hora,
       date_trunc('week', t.data_publicado)::date AS semana,
       char_length(t.texto) AS tamanho
FROM Tweet t;

-- Uma linha por post e assunto; o post conta uma vez mesmo com várias hashtags do assunto.
CREATE VIEW vw_post_assunto AS
SELECT DISTINCT h.nome_tendencia AS assunto, m.tweet_id
FROM Mencao m
JOIN Hashtag h ON h.texto = m.texto_hashtag
WHERE h.nome_tendencia IS NOT NULL;
