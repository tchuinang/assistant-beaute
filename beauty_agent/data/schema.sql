-- Schéma MySQL 8. Pour SQLite, database.py adapte seulement la syntaxe des clés auto-incrémentées.

CREATE TABLE skin_types (
    id INTEGER AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    characteristics TEXT
);

CREATE TABLE skin_problems (
    id INTEGER AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    causes TEXT
);

CREATE TABLE ingredients (
    id INTEGER AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    properties TEXT,
    benefits TEXT,
    potential_risks TEXT
);

CREATE TABLE products (
    id INTEGER AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    brand VARCHAR(100) NOT NULL,
    category VARCHAR(30) NOT NULL,
    description TEXT,
    price DECIMAL(10, 2) NOT NULL,
    bio_certified BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE product_ingredients (
    product_id INTEGER NOT NULL,
    ingredient_id INTEGER NOT NULL,
    PRIMARY KEY (product_id, ingredient_id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (ingredient_id) REFERENCES ingredients (id)
);

CREATE TABLE product_skin_types (
    product_id INTEGER NOT NULL,
    skin_type_id INTEGER NOT NULL,
    PRIMARY KEY (product_id, skin_type_id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (skin_type_id) REFERENCES skin_types (id)
);

CREATE TABLE product_skin_problems (
    product_id INTEGER NOT NULL,
    skin_problem_id INTEGER NOT NULL,
    PRIMARY KEY (product_id, skin_problem_id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (skin_problem_id) REFERENCES skin_problems (id)
);

CREATE TABLE care_tips (
    id INTEGER AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    skin_type_id INTEGER,
    skin_problem_id INTEGER,
    FOREIGN KEY (skin_type_id) REFERENCES skin_types (id),
    FOREIGN KEY (skin_problem_id) REFERENCES skin_problems (id)
);
