-- Solo tablas nuevas. Ejecutar mediante el preparador, tras auditar el destino.
CREATE TABLE IF NOT EXISTS plataformas (
 id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 nombre VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS preferencias_plataformas (
 usuario_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
 plataforma_id INT UNSIGNED NOT NULL,
 posicion SMALLINT UNSIGNED NOT NULL,
 PRIMARY KEY (usuario_id, plataforma_id),
 UNIQUE (usuario_id, posicion),
 FOREIGN KEY (usuario_id) REFERENCES preferencias(usuario_id) ON DELETE CASCADE,
 FOREIGN KEY (plataforma_id) REFERENCES plataformas(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS calificaciones (
 id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci PRIMARY KEY,
 usuario_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
 juego_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
 puntaje DECIMAL(2,1) NOT NULL,
 comentario MEDIUMTEXT NULL,
 fecha DATETIME(6) NULL,
 visible BOOLEAN NOT NULL DEFAULT TRUE,
 UNIQUE (usuario_id, juego_id),
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 CHECK (puntaje >= 0.5 AND puntaje <= 5 AND MOD(puntaje, 0.5) = 0),
 INDEX idx_calificaciones_juego (juego_id, visible, fecha),
 INDEX idx_calificaciones_usuario (usuario_id, fecha, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS sesiones (
 id VARCHAR(128) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 usuario_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
 expira DATETIME(6) NOT NULL,
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 INDEX idx_sesiones_expira (expira)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS registros (
 id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci PRIMARY KEY,
 usuario_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL,
 actor_original_id CHAR(24) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
 accion VARCHAR(100) NOT NULL,
 recurso MEDIUMTEXT NOT NULL,
 fecha DATETIME(6) NULL,
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL,
 INDEX idx_registros_fecha (fecha, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS migraciones_usuarios (
 version VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 estado ENUM('preparado', 'aplicado') NOT NULL,
 esquema_sha256 CHAR(64) CHARACTER SET ascii NOT NULL,
 aplicada_en DATETIME(6) NULL,
 resumen JSON NOT NULL
) ENGINE=InnoDB;
