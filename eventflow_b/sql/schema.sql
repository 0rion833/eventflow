-- EventFlow — схема PostgreSQL (генерируется из моделей SQLAlchemy)
-- Применение:  psql "host=127.0.0.1 port=45555 user=postgres dbname=eventflow" -f sql/schema.sql
-- Или в отдельную схему:  SET search_path TO eventflow_v2;  и выполнить этот файл.
--
-- Важно: id здесь integer (SERIAL), а НЕ uuid. Если в базе уже есть старая
-- схема с uuid-ключами, накатывайте это в отдельную схему eventflow_v2,
-- чтобы не смешивать типы и не потерять данные.

BEGIN;

CREATE TABLE users (
	id SERIAL NOT NULL, 
	public_code VARCHAR(16), 
	username VARCHAR(64) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	org_name VARCHAR(120), 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(16) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_users_role CHECK (role IN ('guest','user','admin'))
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE UNIQUE INDEX ix_users_public_code ON users (public_code);

CREATE UNIQUE INDEX ix_users_username ON users (username);

CREATE TABLE events (
	id SERIAL NOT NULL, 
	organizer_id INTEGER NOT NULL, 
	title VARCHAR(180) NOT NULL, 
	description TEXT, 
	address VARCHAR(255), 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	is_private BOOLEAN NOT NULL, 
	is_published BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_events_dates CHECK (starts_at < ends_at), 
	FOREIGN KEY(organizer_id) REFERENCES users (id)
);

CREATE INDEX ix_events_organizer_id ON events (organizer_id);

CREATE TABLE event_blocks (
	id SERIAL NOT NULL, 
	event_id INTEGER NOT NULL, 
	title VARCHAR(180) NOT NULL, 
	kind VARCHAR(24) NOT NULL, 
	description TEXT, 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_blocks_dates CHECK (starts_at < ends_at), 
	CONSTRAINT ck_blocks_kind CHECK (kind IN ('registration','opening','session','break','lunch','closing','other')), 
	FOREIGN KEY(event_id) REFERENCES events (id)
);

CREATE INDEX ix_event_blocks_event_id ON event_blocks (event_id);

CREATE INDEX ix_event_blocks_event_start ON event_blocks (event_id, starts_at);

CREATE TABLE rooms (
	id SERIAL NOT NULL, 
	event_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	venue_type VARCHAR(32) NOT NULL, 
	capacity INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rooms_event_name UNIQUE (event_id, name), 
	CONSTRAINT ck_rooms_capacity CHECK (capacity > 0 AND capacity <= 10000), 
	FOREIGN KEY(event_id) REFERENCES events (id)
);

CREATE INDEX ix_rooms_event_id ON rooms (event_id);

CREATE TABLE activities (
	id SERIAL NOT NULL, 
	event_id INTEGER NOT NULL, 
	room_id INTEGER, 
	title VARCHAR(180) NOT NULL, 
	description TEXT, 
	starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	ends_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	capacity INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_activities_capacity CHECK (capacity > 0 AND capacity <= 10000), 
	CONSTRAINT ck_activities_dates CHECK (starts_at < ends_at), 
	FOREIGN KEY(event_id) REFERENCES events (id), 
	FOREIGN KEY(room_id) REFERENCES rooms (id)
);

CREATE INDEX ix_activities_event_id ON activities (event_id);

CREATE INDEX ix_activities_event_start ON activities (event_id, starts_at);

CREATE TABLE reactions (
	id SERIAL NOT NULL, 
	activity_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	emoji VARCHAR(32) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_reactions_activity_user_emoji UNIQUE (activity_id, user_id, emoji), 
	FOREIGN KEY(activity_id) REFERENCES activities (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_reactions_activity_id ON reactions (activity_id);

CREATE INDEX ix_reactions_user_id ON reactions (user_id);

CREATE INDEX ix_reactions_emoji ON reactions (emoji);

CREATE TABLE registrations (
	id SERIAL NOT NULL, 
	activity_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	checked_in_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_registrations_activity_user UNIQUE (activity_id, user_id), 
	CONSTRAINT ck_registrations_status CHECK (status IN ('active','cancelled')), 
	FOREIGN KEY(activity_id) REFERENCES activities (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_registrations_activity_status ON registrations (activity_id, status);

CREATE INDEX ix_registrations_user_status ON registrations (user_id, status);

CREATE INDEX ix_registrations_user_id ON registrations (user_id);

CREATE INDEX ix_registrations_activity_id ON registrations (activity_id);

CREATE TABLE waitlist_entries (
	id SERIAL NOT NULL, 
	activity_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_waitlist_activity_user UNIQUE (activity_id, user_id), 
	FOREIGN KEY(activity_id) REFERENCES activities (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_waitlist_entries_activity_id ON waitlist_entries (activity_id);

CREATE INDEX ix_waitlist_entries_user_id ON waitlist_entries (user_id);

CREATE INDEX ix_waitlist_activity_created ON waitlist_entries (activity_id, created_at);

COMMIT;
