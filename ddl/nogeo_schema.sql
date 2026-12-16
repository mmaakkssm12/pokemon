CREATE TABLE record_type (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE place (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(100) NOT NULL UNIQUE,
    lat     DOUBLE NOT NULL,
    lon     DOUBLE NOT NULL,
    CONSTRAINT chk_place_lat CHECK (lat >= 59.5845 AND lat <= 67.5212),
    CONSTRAINT chk_place_lon CHECK (lon >= 47.95205 AND lon <= 64.0512)
);

CREATE TABLE rarity (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE habitat (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE element_type (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE ability (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE image (
    id          SMALLINT PRIMARY KEY,
    filename    VARCHAR(255) NOT NULL UNIQUE,
    source_url  TEXT NOT NULL
);

CREATE TABLE municipality (
    id      SMALLINT PRIMARY KEY,
    name    VARCHAR(100) NOT NULL UNIQUE,
    osm_id  BIGINT NOT NULL UNIQUE,
    lon_min DOUBLE NOT NULL,
    lon_max DOUBLE NOT NULL,
    lat_min DOUBLE NOT NULL,
    lat_max DOUBLE NOT NULL
);

CREATE TABLE record (
    id              VARCHAR(12) PRIMARY KEY,
    record_type_id  SMALLINT NOT NULL REFERENCES record_type(id),
    place_id        SMALLINT NOT NULL REFERENCES place(id),
    rarity_id       SMALLINT NOT NULL REFERENCES rarity(id),
    habitat_id      SMALLINT NOT NULL REFERENCES habitat(id),
    image_id        SMALLINT NOT NULL REFERENCES image(id),
    name            VARCHAR(255) NOT NULL,
    name_ru         VARCHAR(255) NOT NULL,
    dex_no          INTEGER NOT NULL UNIQUE,
    description     TEXT NOT NULL,
    level           SMALLINT NOT NULL CHECK (level >= 1 AND level <= 100),
    hp              SMALLINT NOT NULL CHECK (hp >= 1),
    attack          SMALLINT NOT NULL CHECK (attack >= 1),
    defense         SMALLINT NOT NULL CHECK (defense >= 1),
    sp_atk          SMALLINT NOT NULL CHECK (sp_atk >= 1),
    sp_def          SMALLINT NOT NULL CHECK (sp_def >= 1),
    speed           SMALLINT NOT NULL CHECK (speed >= 1),
    height_m        DOUBLE NOT NULL CHECK (height_m > 0),
    weight_kg       DOUBLE NOT NULL CHECK (weight_kg > 0),
    spawn_chance    DOUBLE NOT NULL CHECK (spawn_chance > 0 AND spawn_chance <= 1),
    generation      SMALLINT NOT NULL CHECK (generation IN (1, 2, 3)),
    first_seen      DATE NOT NULL,
    lat             DOUBLE NOT NULL CHECK (lat >= 59.5845 AND lat <= 67.5212),
    lon             DOUBLE NOT NULL CHECK (lon >= 48.6812 AND lon <= 64.0512)
);

CREATE TABLE record_element_type (
    record_id       VARCHAR(12) NOT NULL REFERENCES record(id),
    element_type_id SMALLINT NOT NULL REFERENCES element_type(id),
    PRIMARY KEY (record_id, element_type_id)
);

CREATE TABLE record_ability (
    record_id   VARCHAR(12) NOT NULL REFERENCES record(id),
    ability_id  SMALLINT NOT NULL REFERENCES ability(id),
    PRIMARY KEY (record_id, ability_id)
);

CREATE INDEX idx_record_lat      ON record(lat);
CREATE INDEX idx_record_lon      ON record(lon);
CREATE INDEX idx_record_lat_lon  ON record(lat, lon);
CREATE INDEX idx_place_lat_lon   ON place(lat, lon);
CREATE INDEX idx_record_type_id    ON record(record_type_id);
CREATE INDEX idx_record_place_id   ON record(place_id);
CREATE INDEX idx_record_rarity_id  ON record(rarity_id);
CREATE INDEX idx_record_habitat_id ON record(habitat_id);
CREATE INDEX idx_record_image_id   ON record(image_id);
CREATE INDEX idx_record_level      ON record(level);
CREATE INDEX idx_re_element_type   ON record_element_type(element_type_id);
CREATE INDEX idx_re_ability        ON record_ability(ability_id);
CREATE INDEX idx_municipality_bbox ON municipality(lat_min, lon_min);
