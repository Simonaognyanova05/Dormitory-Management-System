"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('dormitories',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('address', sa.String(length=300), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_dormitories')),
    sa.UniqueConstraint('name', name=op.f('uq_dormitories_name')),
    schema='dorm'
    )
    op.create_table('users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('full_name', sa.String(length=200), nullable=False),
    sa.Column('phone', sa.String(length=32), nullable=True),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('can_view_medical', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("NOT can_view_medical OR role = 'admin'", name=op.f('ck_users_medical_admin_only')),
    sa.CheckConstraint("role IN ('student', 'admin')", name=op.f('ck_users_role')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    schema='dorm'
    )
    op.create_index('uq_users_email_lower', 'users', [sa.literal_column('lower(email)')], unique=True, schema='dorm')
    op.create_table('applications',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('admin_note', sa.Text(), nullable=True),
    sa.Column('decision_reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('draft', 'submitted', 'under_review', 'needs_correction', 'approved', 'rejected')", name=op.f('ck_applications_status')),
    sa.ForeignKeyConstraint(['student_id'], ['dorm.users.id'], name=op.f('fk_applications_student_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_applications')),
    schema='dorm'
    )
    op.create_index('ix_applications_status_submitted_at', 'applications', ['status', 'submitted_at'], unique=False, schema='dorm')
    op.create_index(op.f('ix_applications_student_id'), 'applications', ['student_id'], unique=False, schema='dorm')
    op.create_index('uq_applications_open_per_student', 'applications', ['student_id'], unique=True, schema='dorm', postgresql_where=sa.text("status <> 'rejected'"))
    op.create_table('rooms',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('dormitory_id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.String(length=20), nullable=False),
    sa.Column('capacity', sa.SmallInteger(), nullable=False),
    sa.CheckConstraint('capacity > 0', name=op.f('ck_rooms_capacity_positive')),
    sa.ForeignKeyConstraint(['dormitory_id'], ['dorm.dormitories.id'], name=op.f('fk_rooms_dormitory_id_dormitories'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rooms')),
    sa.UniqueConstraint('dormitory_id', 'number', name=op.f('uq_rooms_dormitory_id_number')),
    schema='dorm'
    )
    op.create_table('sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('csrf_token', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['dorm.users.id'], name=op.f('fk_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_sessions_token_hash')),
    schema='dorm'
    )
    op.create_index(op.f('ix_sessions_user_id'), 'sessions', ['user_id'], unique=False, schema='dorm')
    op.create_table('student_profiles',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('faculty_number', sa.String(length=12), nullable=True),
    sa.Column('specialty', sa.String(length=200), nullable=True),
    sa.Column('course', sa.SmallInteger(), nullable=True),
    sa.Column('permanent_address', sa.String(length=300), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('course BETWEEN 1 AND 6', name=op.f('ck_student_profiles_course_range')),
    sa.ForeignKeyConstraint(['user_id'], ['dorm.users.id'], name=op.f('fk_student_profiles_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_student_profiles')),
    sa.UniqueConstraint('faculty_number', name=op.f('uq_student_profiles_faculty_number')),
    schema='dorm'
    )
    op.create_table('application_status_history',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('application_id', sa.Uuid(), nullable=False),
    sa.Column('from_status', sa.String(length=20), nullable=True),
    sa.Column('to_status', sa.String(length=20), nullable=False),
    sa.Column('changed_by', sa.Uuid(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['application_id'], ['dorm.applications.id'], name=op.f('fk_application_status_history_application_id_applications'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['changed_by'], ['dorm.users.id'], name=op.f('fk_application_status_history_changed_by_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_application_status_history')),
    schema='dorm'
    )
    op.create_index(op.f('ix_application_status_history_application_id'), 'application_status_history', ['application_id'], unique=False, schema='dorm')
    op.create_table('documents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('application_id', sa.Uuid(), nullable=False),
    sa.Column('doc_type', sa.String(length=40), nullable=False),
    sa.Column('original_filename', sa.String(length=255), nullable=False),
    sa.Column('storage_key', sa.String(length=64), nullable=False),
    sa.Column('mime_type', sa.String(length=100), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('review_status', sa.String(length=20), nullable=False),
    sa.Column('processing_status', sa.String(length=20), nullable=False),
    sa.CheckConstraint("doc_type IN ('student_status_certificate', 'placement_order', 'placement_form', 'address_registration', 'medical', 'motivational_letter')", name=op.f('ck_documents_doc_type')),
    sa.CheckConstraint("processing_status IN ('not_applicable', 'not_started', 'pending', 'processing', 'succeeded', 'partial', 'failed')", name=op.f('ck_documents_processing_status')),
    sa.CheckConstraint("review_status IN ('pending', 'accepted', 'needs_replacement')", name=op.f('ck_documents_review_status')),
    sa.ForeignKeyConstraint(['application_id'], ['dorm.applications.id'], name=op.f('fk_documents_application_id_applications'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_documents_storage_key')),
    schema='dorm'
    )
    op.create_index(op.f('ix_documents_application_id'), 'documents', ['application_id'], unique=False, schema='dorm')
    op.create_table('notifications',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('recipient_id', sa.Uuid(), nullable=False),
    sa.Column('application_id', sa.Uuid(), nullable=True),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['application_id'], ['dorm.applications.id'], name=op.f('fk_notifications_application_id_applications'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['recipient_id'], ['dorm.users.id'], name=op.f('fk_notifications_recipient_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications')),
    schema='dorm'
    )
    op.create_index('ix_notifications_recipient_read', 'notifications', ['recipient_id', 'read_at'], unique=False, schema='dorm')
    op.create_table('placements',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('application_id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('room_id', sa.Uuid(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'ended')", name=op.f('ck_placements_status')),
    sa.CheckConstraint('end_date IS NULL OR end_date >= start_date', name=op.f('ck_placements_dates_ordered')),
    sa.ForeignKeyConstraint(['application_id'], ['dorm.applications.id'], name=op.f('fk_placements_application_id_applications'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['room_id'], ['dorm.rooms.id'], name=op.f('fk_placements_room_id_rooms'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['student_id'], ['dorm.users.id'], name=op.f('fk_placements_student_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_placements')),
    schema='dorm'
    )
    op.create_index('ix_placements_active_room', 'placements', ['room_id'], unique=False, schema='dorm', postgresql_where=sa.text("status = 'active'"))
    op.create_index('uq_placements_active_student', 'placements', ['student_id'], unique=True, schema='dorm', postgresql_where=sa.text("status = 'active'"))
    op.create_table('document_jobs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('attempt_no', sa.SmallInteger(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('error_code', sa.String(length=50), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('run_after', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('ocr', 'letter_evaluation')", name=op.f('ck_document_jobs_kind')),
    sa.CheckConstraint("status IN ('pending', 'processing', 'succeeded', 'partial', 'failed')", name=op.f('ck_document_jobs_status')),
    sa.ForeignKeyConstraint(['document_id'], ['dorm.documents.id'], name=op.f('fk_document_jobs_document_id_documents'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_jobs')),
    sa.UniqueConstraint('document_id', 'kind', 'attempt_no', name=op.f('uq_document_jobs_document_id_kind_attempt_no')),
    schema='dorm'
    )
    op.create_index(op.f('ix_document_jobs_document_id'), 'document_jobs', ['document_id'], unique=False, schema='dorm')
    op.create_index('ix_document_jobs_status_run_after', 'document_jobs', ['status', 'run_after'], unique=False, schema='dorm')
    op.create_table('extracted_fields',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('field_name', sa.String(length=50), nullable=False),
    sa.Column('extracted_value', sa.Text(), nullable=True),
    sa.Column('issue_codes', postgresql.ARRAY(sa.String(length=30)), server_default='{}', nullable=False),
    sa.Column('confirmed_value', sa.Text(), nullable=True),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('confirmed_by', sa.Uuid(), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("state IN ('extracted', 'corrected', 'confirmed')", name=op.f('ck_extracted_fields_state')),
    sa.ForeignKeyConstraint(['confirmed_by'], ['dorm.users.id'], name=op.f('fk_extracted_fields_confirmed_by_users'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['document_id'], ['dorm.documents.id'], name=op.f('fk_extracted_fields_document_id_documents'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_extracted_fields')),
    sa.UniqueConstraint('document_id', 'field_name', name=op.f('uq_extracted_fields_document_id_field_name')),
    schema='dorm'
    )
    op.create_table('letter_evaluations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('document_id', sa.Uuid(), nullable=False),
    sa.Column('overall_score', sa.Numeric(precision=3, scale=2), nullable=False),
    sa.Column('eligibility_result', sa.String(length=40), nullable=False),
    sa.Column('scores', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('eligibility', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("eligibility_result IN ('not_eligible_according_to_letter', 'all_conditions_indicated_as_met', 'manual_review')", name=op.f('ck_letter_evaluations_eligibility_result')),
    sa.ForeignKeyConstraint(['document_id'], ['dorm.documents.id'], name=op.f('fk_letter_evaluations_document_id_documents'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_letter_evaluations')),
    sa.UniqueConstraint('document_id', name=op.f('uq_letter_evaluations_document_id')),
    schema='dorm'
    )


def downgrade() -> None:
    op.drop_table('letter_evaluations', schema='dorm')
    op.drop_table('extracted_fields', schema='dorm')
    op.drop_index('ix_document_jobs_status_run_after', table_name='document_jobs', schema='dorm')
    op.drop_index(op.f('ix_document_jobs_document_id'), table_name='document_jobs', schema='dorm')
    op.drop_table('document_jobs', schema='dorm')
    op.drop_index('uq_placements_active_student', table_name='placements', schema='dorm', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('ix_placements_active_room', table_name='placements', schema='dorm', postgresql_where=sa.text("status = 'active'"))
    op.drop_table('placements', schema='dorm')
    op.drop_index('ix_notifications_recipient_read', table_name='notifications', schema='dorm')
    op.drop_table('notifications', schema='dorm')
    op.drop_index(op.f('ix_documents_application_id'), table_name='documents', schema='dorm')
    op.drop_table('documents', schema='dorm')
    op.drop_index(op.f('ix_application_status_history_application_id'), table_name='application_status_history', schema='dorm')
    op.drop_table('application_status_history', schema='dorm')
    op.drop_table('student_profiles', schema='dorm')
    op.drop_index(op.f('ix_sessions_user_id'), table_name='sessions', schema='dorm')
    op.drop_table('sessions', schema='dorm')
    op.drop_table('rooms', schema='dorm')
    op.drop_index('uq_applications_open_per_student', table_name='applications', schema='dorm', postgresql_where=sa.text("status <> 'rejected'"))
    op.drop_index(op.f('ix_applications_student_id'), table_name='applications', schema='dorm')
    op.drop_index('ix_applications_status_submitted_at', table_name='applications', schema='dorm')
    op.drop_table('applications', schema='dorm')
    op.drop_index('uq_users_email_lower', table_name='users', schema='dorm')
    op.drop_table('users', schema='dorm')
    op.drop_table('dormitories', schema='dorm')
