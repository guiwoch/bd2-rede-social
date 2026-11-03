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

