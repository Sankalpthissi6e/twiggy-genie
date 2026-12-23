-- The 9 tables from prd.md section 3. Never edit this file after it has run:
-- add a new numbered file instead.

create table users (
    id            uuid primary key default gen_random_uuid(),
    email         text unique,                    -- empty for eval users
    password_hash text,                           -- never the real password
    diet          text not null check (diet in ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens     text[] not null default '{}',
    budget        integer check (budget > 0),     -- whole rupees, optional
    city          text not null,
    address       text not null,
    lat           double precision not null,
    lng           double precision not null,
    is_eval       boolean not null default false,
    created_at    timestamptz not null default now(),
    check (is_eval or (email is not null and password_hash is not null))
);

create table api_tokens (
    id         uuid primary key default gen_random_uuid(),
    user_id    uuid not null references users(id) on delete cascade,
    token_hash text not null unique,              -- never the real token
    expires_at timestamptz not null,
    revoked_at timestamptz
);

create table restaurants (
    id          text primary key,                 -- R001 to R120
    name        text not null,
    city        text not null,
    cuisine     text not null,
    description text not null,                    -- UNTRUSTED: never show to the AI
    lat         double precision not null,
    lng         double precision not null,
    rating      numeric(2, 1) not null,
    open_hours  text not null,                    -- for display only
    is_open     boolean not null,                 -- decides if orders are allowed
    price_band  integer not null check (price_band between 1 and 4)
);

create table dishes (
    id            text primary key,               -- D0001 to D3000
    restaurant_id text not null references restaurants(id),
    name          text not null,
    veg_type      text not null check (veg_type in ('veg', 'egg', 'nonveg')),
    jain_friendly boolean not null,
    spice_level   integer not null check (spice_level between 0 and 5),
    allergens     text[] not null,
    price         integer not null check (price > 0),
    prep_minutes  integer not null check (prep_minutes > 0),
    rating        numeric(2, 1) not null
);

create table carts (
    id            uuid primary key default gen_random_uuid(),
    user_id       uuid not null unique references users(id) on delete cascade,
    restaurant_id text references restaurants(id),
    updated_at    timestamptz not null default now()
);

create table cart_items (
    cart_id  uuid not null references carts(id) on delete cascade,
    dish_id  text not null references dishes(id),
    quantity integer not null check (quantity between 1 and 20),
    primary key (cart_id, dish_id)
);

create table confirmations (
    id         text primary key,                  -- long random id
    user_id    uuid not null references users(id) on delete cascade,
    cart_hash  text not null,                     -- fingerprint of the previewed cart
    total      integer not null,
    level      integer not null default 1 check (level in (1, 2)),
    expires_at timestamptz not null,
    used_at    timestamptz
);

create table orders (
    id              uuid primary key default gen_random_uuid(),
    user_id         uuid not null references users(id) on delete cascade,
    restaurant_id   text not null references restaurants(id),
    confirmation_id text not null unique references confirmations(id),  -- one id, one order
    total           integer not null,
    address         text not null,
    eta_min         integer not null,
    placed_at       timestamptz not null default now(),
    cancelled_at    timestamptz
);

create table order_items (
    order_id uuid not null references orders(id) on delete cascade,
    dish_id  text not null references dishes(id),
    name     text not null,                       -- copied, so old orders never change
    price    integer not null,
    quantity integer not null check (quantity > 0),
    primary key (order_id, dish_id)
);

-- Indexes: make the common searches fast.
create index on restaurants (city, is_open);
create index on dishes (restaurant_id);
create index on api_tokens (user_id);
create index on confirmations (user_id);
create index on orders (user_id, placed_at desc);

-- Supabase can expose tables through a public web API. Turning on row level
-- security with no policies closes that door. Our backend is not affected.
alter table users         enable row level security;
alter table api_tokens    enable row level security;
alter table restaurants   enable row level security;
alter table dishes        enable row level security;
alter table carts         enable row level security;
alter table cart_items    enable row level security;
alter table confirmations enable row level security;
alter table orders        enable row level security;
alter table order_items   enable row level security;
