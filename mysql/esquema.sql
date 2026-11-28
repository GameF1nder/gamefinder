-- MySQL 8.0.16 o superior. Fechas UTC e identificadores MongoDB conservados.
CREATE TABLE IF NOT EXISTS usuarios (
 id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 nombre VARCHAR(255) NOT NULL,
 correo VARCHAR(254) COLLATE utf8mb4_0900_as_ci NOT NULL UNIQUE,
 contrasena_hash VARCHAR(255) CHARACTER SET ascii NOT NULL,
 fecha_registro DATETIME(6) NULL,
 rol VARCHAR(32) NOT NULL DEFAULT 'usuario',
 activo BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS preferencias (
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 precio_min DOUBLE NOT NULL,
 precio_max DOUBLE NOT NULL,
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 CHECK (precio_min >= 0 AND precio_max >= precio_min)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS generos (
 id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 nombre VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS plataformas (
 id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 nombre VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_as_cs;
CREATE TABLE IF NOT EXISTS preferencias_generos (
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 genero_id INT UNSIGNED NOT NULL,
 posicion SMALLINT UNSIGNED NOT NULL,
 PRIMARY KEY (usuario_id, genero_id),
 UNIQUE (usuario_id, posicion),
 FOREIGN KEY (usuario_id) REFERENCES preferencias(usuario_id) ON DELETE CASCADE,
 FOREIGN KEY (genero_id) REFERENCES generos(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS preferencias_plataformas (
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 plataforma_id INT UNSIGNED NOT NULL,
 posicion SMALLINT UNSIGNED NOT NULL,
 PRIMARY KEY (usuario_id, plataforma_id),
 UNIQUE (usuario_id, posicion),
 FOREIGN KEY (usuario_id) REFERENCES preferencias(usuario_id) ON DELETE CASCADE,
 FOREIGN KEY (plataforma_id) REFERENCES plataformas(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS lista_deseados (
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 juego_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 fecha_agregado DATETIME(6) NULL,
 PRIMARY KEY (usuario_id, juego_id),
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 INDEX idx_deseados_juego (juego_id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS calificaciones (
 id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 juego_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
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
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 expira DATETIME(6) NOT NULL,
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 INDEX idx_sesiones_expira (expira)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS registros (
 id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
 usuario_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NULL,
 actor_original_id CHAR(24) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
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
