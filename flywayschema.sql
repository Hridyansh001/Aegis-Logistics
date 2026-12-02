CREATE TABLE bases (
    base_id         BIGINT AUTO_INCREMENT PRIMARY KEY,
    code            VARCHAR(20) UNIQUE NOT NULL,
    name            VARCHAR(100) NOT NULL,
    echelon_type    VARCHAR(30) NOT NULL,
    parent_base_id  BIGINT,
    latitude        DOUBLE NOT NULL,
    longitude       DOUBLE NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    CONSTRAINT fk_bases_parent FOREIGN KEY (parent_base_id) REFERENCES bases(base_id)
) ENGINE=InnoDB;

CREATE TABLE corridors (
    corridor_id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    code            VARCHAR(30) UNIQUE NOT NULL,
    from_base_id    BIGINT NOT NULL,
    to_base_id      BIGINT NOT NULL,
    distance_km     DOUBLE NOT NULL,
    max_tonnage     DOUBLE NOT NULL,
    threat_score    DOUBLE NOT NULL DEFAULT 0.0,
    status          VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    CONSTRAINT fk_corridors_from FOREIGN KEY (from_base_id) REFERENCES bases(base_id),
    CONSTRAINT fk_corridors_to   FOREIGN KEY (to_base_id)   REFERENCES bases(base_id)
) ENGINE=InnoDB;

CREATE TABLE supply_items (
    item_id         BIGINT AUTO_INCREMENT PRIMARY KEY,
    nato_stock_num  VARCHAR(30) UNIQUE NOT NULL,
    name            VARCHAR(100) NOT NULL,
    category        VARCHAR(30) NOT NULL,
    unit_weight_kg  DOUBLE NOT NULL
) ENGINE=InnoDB;

CREATE TABLE inventory_batches (
    batch_id        BIGINT AUTO_INCREMENT PRIMARY KEY,
    base_id         BIGINT NOT NULL,
    item_id         BIGINT NOT NULL,
    batch_code      VARCHAR(40) UNIQUE NOT NULL,
    available_qty   INT NOT NULL CHECK (available_qty >= 0),
    reserved_qty    INT NOT NULL DEFAULT 0 CHECK (reserved_qty >= 0),
    daily_burn_rate DOUBLE NOT NULL DEFAULT 0.0,
    expiry_date     DATE,
    version         BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT fk_batches_base FOREIGN KEY (base_id) REFERENCES bases(base_id),
    CONSTRAINT fk_batches_item FOREIGN KEY (item_id) REFERENCES supply_items(item_id)
) ENGINE=InnoDB;

CREATE TABLE requisitions (
    requisition_id  BIGINT AUTO_INCREMENT PRIMARY KEY,
    target_base_id  BIGINT NOT NULL,
    item_id         BIGINT NOT NULL,
    requested_qty   INT NOT NULL CHECK (requested_qty > 0),
    priority        VARCHAR(20) NOT NULL,
    status          VARCHAR(25) NOT NULL DEFAULT 'PENDING',
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_req_base FOREIGN KEY (target_base_id) REFERENCES bases(base_id),
    CONSTRAINT fk_req_item FOREIGN KEY (item_id)        REFERENCES supply_items(item_id)
) ENGINE=InnoDB;

CREATE TABLE convoys (
    convoy_id       BIGINT AUTO_INCREMENT PRIMARY KEY,
    callsign        VARCHAR(30) UNIQUE NOT NULL,
    requisition_id  BIGINT NOT NULL,
    origin_base_id  BIGINT NOT NULL,
    dest_base_id    BIGINT NOT NULL,
    total_tonnage   DOUBLE NOT NULL,
    status          VARCHAR(25) NOT NULL DEFAULT 'STAGING',
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_convoy_req    FOREIGN KEY (requisition_id) REFERENCES requisitions(requisition_id),
    CONSTRAINT fk_convoy_origin FOREIGN KEY (origin_base_id) REFERENCES bases(base_id),
    CONSTRAINT fk_convoy_dest   FOREIGN KEY (dest_base_id)   REFERENCES bases(base_id)
) ENGINE=InnoDB;

CREATE TABLE convoy_route_legs (
    leg_id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    convoy_id       BIGINT NOT NULL,
    leg_sequence    INT NOT NULL,
    corridor_id     BIGINT NOT NULL,
    leg_status      VARCHAR(20) NOT NULL DEFAULT 'PLANNED',
    CONSTRAINT fk_legs_convoy   FOREIGN KEY (convoy_id)   REFERENCES convoys(convoy_id) ON DELETE CASCADE,
    CONSTRAINT fk_legs_corridor FOREIGN KEY (corridor_id) REFERENCES corridors(corridor_id)
) ENGINE=InnoDB;

CREATE TABLE audit_logs (
    log_id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    actor_username  VARCHAR(60) NOT NULL,
    actor_role      VARCHAR(30) NOT NULL,
    action_type     VARCHAR(50) NOT NULL,
    entity_type     VARCHAR(30) NOT NULL,
    entity_id       BIGINT NOT NULL,
    details         TEXT NOT NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE INDEX idx_batches_base_item ON inventory_batches(base_id, item_id);
CREATE INDEX idx_corridors_from ON corridors(from_base_id, status);