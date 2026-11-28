-- Estructuras facilitadas por el usuario. Solo referencia y pruebas locales.
CREATE TABLE usuarios (
 id CHAR(24) NOT NULL,
 nombre VARCHAR(100) NOT NULL,
 correo VARCHAR(255) NOT NULL,
 contrasena_hash VARCHAR(255) NOT NULL,
 fecha_registro DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 PRIMARY KEY (id), UNIQUE KEY correo (correo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE preferencias (
 usuario_id CHAR(24) NOT NULL,
 precio_min DECIMAL(10,2) NOT NULL DEFAULT '0.00',
 precio_max DECIMAL(10,2) NOT NULL,
 PRIMARY KEY (usuario_id),
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE,
 CHECK (precio_min >= 0), CHECK (precio_max >= precio_min)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE generos (
 id INT NOT NULL AUTO_INCREMENT,
 nombre VARCHAR(100) NOT NULL,
 PRIMARY KEY (id), UNIQUE KEY nombre (nombre)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE preferencias_generos (
 usuario_id CHAR(24) NOT NULL, genero_id INT NOT NULL,
 PRIMARY KEY (usuario_id,genero_id), KEY genero_id (genero_id),
 FOREIGN KEY (usuario_id) REFERENCES preferencias(usuario_id) ON DELETE CASCADE,
 FOREIGN KEY (genero_id) REFERENCES generos(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
CREATE TABLE lista_deseados (
 usuario_id CHAR(24) NOT NULL, juego_id CHAR(24) NOT NULL,
 fecha_agregado DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
 PRIMARY KEY (usuario_id,juego_id), KEY idx_juego_id (juego_id),
 FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
