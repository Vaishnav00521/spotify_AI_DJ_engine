from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tracks",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("artist", sa.Text(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("audio_asset_url", sa.Text(), nullable=True),
        sa.Column("bpm", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("camelot_key", sa.String(length=3), nullable=False),
        sa.Column("energy", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("valence", sa.Numeric(precision=3, scale=2), nullable=False),
        sa.Column("artist_bio", sa.Text(), server_default="", nullable=False),
        sa.CheckConstraint(
            "camelot_key ~ '^(1[0-2]|[1-9])[AB]$'", name=op.f("ck_tracks_camelot_key_valid")
        ),
        sa.CheckConstraint("bpm > 0 AND bpm <= 300", name=op.f("ck_tracks_bpm_range")),
        sa.CheckConstraint("duration_seconds > 0", name=op.f("ck_tracks_duration_positive")),
        sa.CheckConstraint("energy BETWEEN 0 AND 1", name=op.f("ck_tracks_energy_range")),
        sa.CheckConstraint("valence BETWEEN 0 AND 1", name=op.f("ck_tracks_valence_range")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tracks")),
    )
    op.create_index("ix_tracks_camelot_key_bpm", "tracks", ["camelot_key", "bpm"], unique=False)
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), server_default="listener", nullable=False),
        sa.Column(
            "preferences",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('listener', 'co_dj', 'host', 'admin')", name=op.f("ck_users_role")
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 40", name=op.f("ck_users_display_name_length")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )
    op.create_table(
        "dj_lounges",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("host_user_id", sa.UUID(), nullable=False),
        sa.Column("invite_code", sa.Text(), nullable=False),
        sa.Column("vibe_profile", sa.Text(), nullable=False),
        sa.Column("seed_track_id", sa.Text(), nullable=False),
        sa.Column("current_track_id", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="scheduled", nullable=False),
        sa.Column("max_participants", sa.Integer(), server_default="40", nullable=False),
        sa.Column("bpm_tolerance_pct", sa.Integer(), server_default="8", nullable=False),
        sa.Column(
            "soundclash_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("ai_verbosity", sa.Text(), server_default="normal", nullable=False),
        sa.Column(
            "segue_approval_required", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("locked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "ai_verbosity IN ('quiet', 'normal', 'chatty')", name=op.f("ck_dj_lounges_ai_verbosity")
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'live', 'ended')", name=op.f("ck_dj_lounges_status")
        ),
        sa.CheckConstraint(
            "bpm_tolerance_pct BETWEEN 1 AND 8", name=op.f("ck_dj_lounges_bpm_tolerance_range")
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at",
            name=op.f("ck_dj_lounges_ended_after_started"),
        ),
        sa.CheckConstraint(
            "max_participants BETWEEN 2 AND 50", name=op.f("ck_dj_lounges_max_participants_range")
        ),
        sa.ForeignKeyConstraint(
            ["current_track_id"], ["tracks.id"], name=op.f("fk_dj_lounges_current_track_id_tracks")
        ),
        sa.ForeignKeyConstraint(
            ["host_user_id"], ["users.id"], name=op.f("fk_dj_lounges_host_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["seed_track_id"], ["tracks.id"], name=op.f("fk_dj_lounges_seed_track_id_tracks")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dj_lounges")),
        sa.UniqueConstraint("invite_code", name=op.f("uq_dj_lounges_invite_code")),
    )
    op.create_index("ix_dj_lounges_host_user_id", "dj_lounges", ["host_user_id"], unique=False)
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by"],
            ["refresh_tokens.id"],
            name=op.f("fk_refresh_tokens_replaced_by_refresh_tokens"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"], unique=False)
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_table(
        "track_timeline_events",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("ts_seconds", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            "event_type IN ('sample_credit', 'trivia', 'glossary', 'artist_bio')",
            name=op.f("ck_track_timeline_events_event_type"),
        ),
        sa.CheckConstraint(
            "ts_seconds >= 0", name=op.f("ck_track_timeline_events_ts_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["tracks.id"],
            name=op.f("fk_track_timeline_events_track_id_tracks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_track_timeline_events")),
    )
    op.create_index(
        "ix_track_timeline_events_track_id_ts_seconds",
        "track_timeline_events",
        ["track_id", "ts_seconds"],
        unique=False,
    )
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("msg_type", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("sentiment_score", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("sentiment_bucket", sa.Text(), nullable=True),
        sa.Column("source_events", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("ts_seconds", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "msg_type IN ('chat', 'ai_answer', 'system', 'dj_announcement')",
            name=op.f("ck_chat_messages_msg_type"),
        ),
        sa.CheckConstraint(
            "sentiment_bucket IS NULL OR sentiment_bucket IN ('positive', 'neutral', 'negative')",
            name=op.f("ck_chat_messages_sentiment_bucket"),
        ),
        sa.CheckConstraint(
            "sentiment_score IS NULL OR sentiment_score BETWEEN -1 AND 1",
            name=op.f("ck_chat_messages_sentiment_range"),
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_chat_messages_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_chat_messages_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
    )
    op.create_index(
        "ix_chat_messages_lounge_id_created_at",
        "chat_messages",
        ["lounge_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "interactions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("lounge_id", sa.Text(), nullable=True),
        sa.Column("played_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("liked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "co_listened_with",
            postgresql.ARRAY(sa.UUID()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("played_seconds >= 0", name=op.f("ck_interactions_played_non_negative")),
        sa.ForeignKeyConstraint(
            ["lounge_id"], ["dj_lounges.id"], name=op.f("fk_interactions_lounge_id_dj_lounges")
        ),
        sa.ForeignKeyConstraint(
            ["track_id"], ["tracks.id"], name=op.f("fk_interactions_track_id_tracks")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_interactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interactions")),
    )
    op.create_index("ix_interactions_track_id", "interactions", ["track_id"], unique=False)
    op.create_index(
        "ix_interactions_user_id_created_at",
        "interactions",
        ["user_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "lounge_participants",
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("lounge_role", sa.Text(), server_default="listener", nullable=False),
        sa.Column("muted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("removed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "lounge_role IN ('listener', 'co_dj', 'host')",
            name=op.f("ck_lounge_participants_lounge_role"),
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_lounge_participants_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_lounge_participants_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lounge_id", "user_id", name=op.f("pk_lounge_participants")),
    )
    op.create_index(
        "ix_lounge_participants_user_id", "lounge_participants", ["user_id"], unique=False
    )
    op.create_index(
        "uq_lounge_participants_one_host",
        "lounge_participants",
        ["lounge_id"],
        unique=True,
        postgresql_where=sa.text("lounge_role = 'host'"),
    )
    op.create_table(
        "queue_entries",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("vote_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("source", sa.Text(), server_default="user", nullable=False),
        sa.Column("added_by_user_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.Text(), server_default="queued", nullable=False),
        sa.CheckConstraint(
            "source IN ('user', 'ai', 'battle')", name=op.f("ck_queue_entries_source")
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'played', 'removed')", name=op.f("ck_queue_entries_status")
        ),
        sa.CheckConstraint(
            "vote_count >= 0", name=op.f("ck_queue_entries_vote_count_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["added_by_user_id"], ["users.id"], name=op.f("fk_queue_entries_added_by_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_queue_entries_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["track_id"], ["tracks.id"], name=op.f("fk_queue_entries_track_id_tracks")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_queue_entries")),
    )
    op.create_index(
        "ix_queue_entries_lounge_id_position",
        "queue_entries",
        ["lounge_id", "position"],
        unique=False,
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_index(
        "uq_queue_entries_one_queued_track",
        "queue_entries",
        ["lounge_id", "track_id"],
        unique=True,
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_table(
        "queue_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("state_version", sa.BigInteger(), nullable=True),
        sa.Column("ts", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type IN ('vote', 'reorder', 'segue', 'battleOpened', 'battleVote', 'battleResolved', 'chat', 'sentimentTick', 'join', 'leave', 'hostStatus', 'aiQuestion', 'moderation', 'energyVote', 'reaction', 'session')",
            name=op.f("ck_queue_events_type"),
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_queue_events_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_queue_events_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_queue_events")),
    )
    op.create_index(
        "ix_queue_events_lounge_id_ts", "queue_events", ["lounge_id", "ts"], unique=False
    )
    op.create_table(
        "session_summaries",
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("peak_concurrent", sa.Integer(), nullable=False),
        sa.Column("battles_held", sa.Integer(), nullable=False),
        sa.Column("ai_questions", sa.Integer(), nullable=False),
        sa.Column("tracks_played", sa.Integer(), nullable=False),
        sa.Column("avg_sentiment", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column(
            "sentiment_timeline",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_session_summaries_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lounge_id", name=op.f("pk_session_summaries")),
    )
    op.create_table(
        "soundclash_battles",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("lounge_id", sa.Text(), nullable=False),
        sa.Column("opened_by", sa.Text(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("winning_track_id", sa.Text(), nullable=True),
        sa.Column("tie_broken_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "opened_by IN ('host', 'co_dj', 'ai')", name=op.f("ck_soundclash_battles_opened_by")
        ),
        sa.CheckConstraint(
            "status <> 'resolved' OR winning_track_id IS NOT NULL",
            name=op.f("ck_soundclash_battles_resolved_has_winner"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved')", name=op.f("ck_soundclash_battles_status")
        ),
        sa.CheckConstraint(
            "tie_broken_by IS NULL OR tie_broken_by IN ('host', 'ai')",
            name=op.f("ck_soundclash_battles_tie_broken_by"),
        ),
        sa.CheckConstraint(
            "closes_at > opened_at", name=op.f("ck_soundclash_battles_closes_after_opens")
        ),
        sa.ForeignKeyConstraint(
            ["lounge_id"],
            ["dj_lounges.id"],
            name=op.f("fk_soundclash_battles_lounge_id_dj_lounges"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["winning_track_id"],
            ["tracks.id"],
            name=op.f("fk_soundclash_battles_winning_track_id_tracks"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_soundclash_battles")),
    )
    op.create_index(
        "uq_soundclash_battles_one_open",
        "soundclash_battles",
        ["lounge_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "queue_votes",
        sa.Column("queue_entry_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["queue_entry_id"],
            ["queue_entries.id"],
            name=op.f("fk_queue_votes_queue_entry_id_queue_entries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_queue_votes_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("queue_entry_id", "user_id", name=op.f("pk_queue_votes")),
    )
    op.create_table(
        "soundclash_candidates",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("battle_id", sa.UUID(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("submitted_by_user_id", sa.UUID(), nullable=True),
        sa.Column("vote_count", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "vote_count >= 0", name=op.f("ck_soundclash_candidates_vote_count_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["battle_id"],
            ["soundclash_battles.id"],
            name=op.f("fk_soundclash_candidates_battle_id_soundclash_battles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"],
            ["users.id"],
            name=op.f("fk_soundclash_candidates_submitted_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["track_id"], ["tracks.id"], name=op.f("fk_soundclash_candidates_track_id_tracks")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_soundclash_candidates")),
        sa.UniqueConstraint("battle_id", "id", name=op.f("uq_soundclash_candidates_battle_id_id")),
        sa.UniqueConstraint(
            "battle_id", "track_id", name=op.f("uq_soundclash_candidates_battle_id_track_id")
        ),
    )
    op.create_table(
        "soundclash_votes",
        sa.Column("battle_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("candidate_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["battle_id", "candidate_id"],
            ["soundclash_candidates.battle_id", "soundclash_candidates.id"],
            name=op.f("fk_soundclash_votes_battle_id_candidate_id_soundclash_candidates"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["battle_id"],
            ["soundclash_battles.id"],
            name=op.f("fk_soundclash_votes_battle_id_soundclash_battles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_soundclash_votes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("battle_id", "user_id", name=op.f("pk_soundclash_votes")),
    )


def downgrade() -> None:
    op.drop_table("soundclash_votes")
    op.drop_table("soundclash_candidates")
    op.drop_table("queue_votes")
    op.drop_index(
        "uq_soundclash_battles_one_open",
        table_name="soundclash_battles",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_table("soundclash_battles")
    op.drop_table("session_summaries")
    op.drop_index("ix_queue_events_lounge_id_ts", table_name="queue_events")
    op.drop_table("queue_events")
    op.drop_index(
        "uq_queue_entries_one_queued_track",
        table_name="queue_entries",
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.drop_index(
        "ix_queue_entries_lounge_id_position",
        table_name="queue_entries",
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.drop_table("queue_entries")
    op.drop_index(
        "uq_lounge_participants_one_host",
        table_name="lounge_participants",
        postgresql_where=sa.text("lounge_role = 'host'"),
    )
    op.drop_index("ix_lounge_participants_user_id", table_name="lounge_participants")
    op.drop_table("lounge_participants")
    op.drop_index("ix_interactions_user_id_created_at", table_name="interactions")
    op.drop_index("ix_interactions_track_id", table_name="interactions")
    op.drop_table("interactions")
    op.drop_index("ix_chat_messages_lounge_id_created_at", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index(
        "ix_track_timeline_events_track_id_ts_seconds", table_name="track_timeline_events"
    )
    op.drop_table("track_timeline_events")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_dj_lounges_host_user_id", table_name="dj_lounges")
    op.drop_table("dj_lounges")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_tracks_camelot_key_bpm", table_name="tracks")
    op.drop_table("tracks")
