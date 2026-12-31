-- Banco dos repasses: usuários, tabelas e o histórico que já existia.

CREATE ROLE entregai LOGIN PASSWORD 'entregai';
-- Leitura para a central e para o verificador (que também cadastra restaurantes de teste).
CREATE ROLE central LOGIN PASSWORD 'central';
CREATE ROLE verificador LOGIN PASSWORD 'verificador';

CREATE TABLE restaurants (
    id serial PRIMARY KEY,
    name text NOT NULL,
    pix_key text NOT NULL
);
CREATE TABLE payouts (
    id serial PRIMARY KEY,
    restaurant_id integer NOT NULL REFERENCES restaurants (id),
    order_ref text NOT NULL UNIQUE,
    amount_cents integer NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'paid', 'rejected')),
    failure_reason text,
    bank_transfer_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    paid_at timestamptz
);
CREATE INDEX ON payouts (restaurant_id, id DESC);
CREATE INDEX ON payouts (status);
CREATE TABLE payout_attempts (
    id bigserial PRIMARY KEY,
    payout_id integer NOT NULL REFERENCES payouts (id),
    started_at timestamptz NOT NULL DEFAULT now(),
    error text
);
CREATE INDEX ON payout_attempts (payout_id);

INSERT INTO restaurants (name, pix_key)
SELECT CASE g
         WHEN 7 THEN 'Cantina da Cida'
         ELSE (ARRAY['Pizzaria', 'Lanchonete', 'Bistrô', 'Espetinho', 'Marmitaria'])[1 + g % 5] || ' ' ||
              (ARRAY['do Zé', 'Central', 'da Serra', 'Bom Prato', 'do Lago', 'da Esquina', 'Aurora'])[1 + g % 7]
       END,
       'financeiro+' || g || '@restaurante.example'
FROM generate_series(1, 40) AS g;

-- Repasses pagos em dias anteriores.
INSERT INTO payouts (restaurant_id, order_ref, amount_cents, status, bank_transfer_id, created_at, paid_at)
SELECT 1 + g % 40, 'antigo-' || g, 1200 + g * 53 % 6000, 'paid', 'hist-' || g,
       now() - interval '1 day' - (g || ' minutes')::interval,
       now() - interval '1 day' - (g || ' minutes')::interval
FROM generate_series(1, 200) AS g;

GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO entregai;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO entregai;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO central, verificador;
GRANT INSERT ON restaurants TO verificador;
GRANT USAGE, SELECT ON SEQUENCE restaurants_id_seq TO verificador;
