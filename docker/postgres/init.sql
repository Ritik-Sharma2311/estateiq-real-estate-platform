-- Runs once, on first start of an empty data volume. Each service owns its own database.
CREATE DATABASE estateiq_property;
CREATE DATABASE estateiq_user;
CREATE DATABASE estateiq_enquiry;
CREATE DATABASE estateiq_notification;
\connect estateiq_property
CREATE EXTENSION IF NOT EXISTS postgis;
