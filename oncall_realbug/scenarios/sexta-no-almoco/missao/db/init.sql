-- Banco da Entregaí: usuários, tabelas e dados que já existiam antes do plantão.

-- A aplicação tem um limite de conexões combinado com os outros times.
CREATE ROLE entregai LOGIN PASSWORD 'entregai' CONNECTION LIMIT 10;
-- Outro time, no mesmo banco.
CREATE ROLE financeiro LOGIN PASSWORD 'financeiro';
-- Leitura para a central e para o verificador.
CREATE ROLE central LOGIN PASSWORD 'central';
CREATE ROLE verificador LOGIN PASSWORD 'verificador';
GRANT pg_monitor TO central, verificador;

CREATE TABLE restaurants (
    id serial PRIMARY KEY,
    name text NOT NULL,
    cep text NOT NULL,
    orders_count integer NOT NULL DEFAULT 0
);
CREATE TABLE menu_categories (
    id serial PRIMARY KEY,
    restaurant_id integer NOT NULL REFERENCES restaurants (id),
    name text NOT NULL
);
CREATE INDEX ON menu_categories (restaurant_id);
CREATE TABLE menu_items (
    id serial PRIMARY KEY,
    category_id integer NOT NULL REFERENCES menu_categories (id),
    name text NOT NULL,
    price_cents integer NOT NULL
);
CREATE INDEX ON menu_items (category_id);
CREATE TABLE orders (
    id serial PRIMARY KEY,
    restaurant_id integer NOT NULL REFERENCES restaurants (id),
    customer_cep text NOT NULL,
    subtotal_cents integer NOT NULL,
    freight_cents integer NOT NULL,
    total_cents integer NOT NULL,
    freight_quote_id text,
    status text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE order_items (
    id serial PRIMARY KEY,
    order_id integer NOT NULL REFERENCES orders (id),
    menu_item_id integer NOT NULL REFERENCES menu_items (id),
    quantity integer NOT NULL
);
CREATE INDEX ON order_items (order_id);

INSERT INTO restaurants (name, cep)
SELECT (ARRAY['Cantina', 'Sabor', 'Casa', 'Empório', 'Recanto'])[1 + g % 5] || ' ' ||
       (ARRAY['da Nona', 'do Porto', 'Mineiro', 'da Praça', 'do Cerrado', 'Paulista', 'da Vila', 'do Mar'])[1 + g % 8],
       lpad((1000000 + g * 7919 % 8999999)::text, 8, '0')
FROM generate_series(1, 30) AS g;

INSERT INTO menu_categories (restaurant_id, name)
SELECT r.id, c.name
FROM restaurants AS r
CROSS JOIN (VALUES ('Pratos'), ('Bebidas'), ('Sobremesas')) AS c (name)
ORDER BY r.id;

INSERT INTO menu_items (category_id, name, price_cents)
SELECT c.id, c.name || ' ' || n, 900 + (c.id * 137 + n * 311) % 3500
FROM menu_categories AS c
CROSS JOIN generate_series(1, 4) AS n
ORDER BY c.id, n;

-- Pedidos entregues antes do plantão.
INSERT INTO orders (restaurant_id, customer_cep, subtotal_cents, freight_cents, total_cents, status, created_at)
SELECT 1 + g % 30, lpad((2000000 + g * 104729 % 7999999)::text, 8, '0'),
       1500 + g * 37 % 4000, 500 + g * 13 % 900, 1500 + g * 37 % 4000 + 500 + g * 13 % 900,
       'delivered', now() - (g || ' minutes')::interval
FROM generate_series(1, 300) AS g;

GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO entregai;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO entregai;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO central, verificador;
