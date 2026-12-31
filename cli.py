"""Command line tools: ``flask --app app <command>``."""
from zipfile import BadZipFile

import click

from models.User import Users  # noqa: F401  (registers the model)
from services import images, limits, mailings
from services.auth import MIN_PASSWORD_LENGTH, AuthService
from services.storage import storage_service
from services.subscriptions import subscription_service
from services.unit_of_work import transaction


def register_commands(app):
    @app.cli.command('make-admin')
    @click.argument('email')
    def make_admin(email):
        """Give EMAIL admin access, creating the account if needed."""
        service = AuthService()
        user = service.find_by_email(email)
        if user is None:
            password = click.prompt('Password', hide_input=True, confirmation_prompt=True)
            if len(password) < MIN_PASSWORD_LENGTH:
                raise click.ClickException(f'Use at least {MIN_PASSWORD_LENGTH} characters.')
            if service.register(email, password, '127.0.0.1', is_admin=True) is None:
                raise click.ClickException('This email belongs to a deleted account.')
        else:
            with transaction():
                user.is_admin = True
        click.echo(f'{email} is an admin.')

    @app.cli.command('revoke-admin')
    @click.argument('email')
    def revoke_admin(email):
        """Take admin access away from EMAIL."""
        user = AuthService().find_by_email(email)
        if user is None:
            raise click.ClickException('No such account.')
        with transaction():
            user.is_admin = False
        click.echo(f'{email} is no longer an admin.')

    @app.cli.command('daily')
    def daily():
        """Send reminders and clear old counters. Run once a day."""
        click.echo(f'{limits.forget_old()} old attempts cleared.')
        if app.config['MAIL_SERVER'] and not app.config['SITE_URL']:
            raise click.ClickException('Set SITE_URL so that reminders can link to the site.')
        click.echo(f'{subscription_service.send_reminders()} reminders sent.')

    @app.cli.command('send-mail')
    def send_mail():
        """Write the letters that are due and send what is waiting. Run every few minutes."""
        if not app.config['MAIL_SERVER']:
            click.echo('MAIL_SERVER is not set, so nothing is sent.')
            return
        if not app.config['SITE_URL']:
            raise click.ClickException('Set SITE_URL so that letters can link to the site.')
        mailings.write_due()
        click.echo(f'{mailings.send_waiting()} letters sent.')

    def copy_covers(work, limit):
        saved, failed = work(
            app.config['MINIO_BOOK_COVER_BUCKET'], limit,
            report=lambda done, total, missed: click.echo(f'{done} of {total} ({missed} failed)'),
        )
        for row, name, reason in failed:
            click.echo(f'FAILED {row}: {name} ({reason})', err=True)
        click.echo(f'{saved} covers copied, {len(failed)} failed.')
        if failed:
            raise click.ClickException('Run the command again to retry the failed ones.')

    @app.cli.command('fetch-covers')
    @click.option('--limit', type=int, help='Stop after this many, to try it out.')
    def fetch_covers(limit):
        """Copy covers hosted on other sites into the storage."""
        copy_covers(images.fetch_covers, limit)

    @app.cli.command('find-covers')
    @click.option('--limit', type=int, help='Stop after this many, to try it out.')
    def find_covers(limit):
        """Find covers on Blinkist, by English title, for books that have none."""
        copy_covers(images.find_missing_covers, limit)

    @app.cli.command('attach-covers')
    @click.argument('archive', type=click.Path(exists=True, dir_okay=False))
    @click.option('--limit', type=int, help='Stop after this many, to try it out.')
    @click.option('--replace', is_flag=True, help='Also replace the covers that books already have.')
    def attach_covers(archive, limit, replace):
        """Give books the pictures in the zip file ARCHIVE, named after each book's address."""
        try:
            saved, had, failed = images.attach_covers(
                archive, app.config['MINIO_BOOK_COVER_BUCKET'], limit, replace,
                report=lambda done, total: click.echo(f'{done} of {total}'),
            )
        except BadZipFile:
            raise click.ClickException('This is not a zip file.')
        for name, reason in failed:
            click.echo(f'SKIPPED {name}: {reason}', err=True)
        click.echo(f'{saved} covers attached, {had} books already had one, {len(failed)} files skipped.')

    @app.cli.command('backup-media')
    @click.argument('folder')
    def backup_media(folder):
        """Copy new covers and recordings into FOLDER."""
        click.echo(f'{storage_service.backup(folder)} files copied.')

    @app.cli.command('restore-media')
    @click.argument('folder')
    def restore_media(folder):
        """Send the files in FOLDER back to the storage."""
        click.echo(f'{storage_service.restore(folder)} files restored.')
