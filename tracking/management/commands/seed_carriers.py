# -*- coding: utf-8 -*-
"""
Seed initial data for the tracking module.

Creates Carrier and StatusMapping records for Global Cargo and Correios.
Credentials are read from settings.TRACKING (populated from environment variables).

Usage:
    python manage.py seed_carriers
    python manage.py seed_carriers --dry-run
"""
from django.core.management.base import BaseCommand
from django.conf import settings


GLOBAL_CARGO_MAPPINGS = [
    # ── Collected / start ─────────────────────────────────────────────────────
    ('CT-e EMITIDO COM SUCESSO',            'COLLECTED'),
    ('CTE LIBERADO PARA TRANSPORTE',        'COLLECTED'),
    ('Processo de Transporte iniciado',     'COLLECTED'),

    # ── In transit ───────────────────────────────────────────────────────────
    ('MERCADORIA EM TRANSITO',              'IN_TRANSIT'),
    ('CARGA EM TRANSITO PARA ENTREGA',      'IN_TRANSIT'),
    ('CARGA MANIFESTADA TRANSFERENCIA',     'IN_TRANSIT'),
    ('Chegada na cidade ou filial de destino', 'IN_TRANSIT'),
    ('Mercadoria em conexão na Filial',     'IN_TRANSIT'),
    ('Mercadoria Redespachada(Entregue no redespacho)', 'IN_TRANSIT'),
    ('Mercadoria Despachada na cia aérea',  'IN_TRANSIT'),

    # ── Delivered ─────────────────────────────────────────────────────────────
    ('Entrega/Coleta Realizada Normalmente', 'DELIVERED'),

    # ── Returned ─────────────────────────────────────────────────────────────
    ('Mercadoria Devolvida ao Cliente de Origem', 'RETURNED'),

    # ── Failed delivery ───────────────────────────────────────────────────────
    ('Nota fiscal retida pela fiscalização',                          'FAILED_DELIVERY'),
    ('Apreensão fiscal da Mercadoria',                                'FAILED_DELIVERY'),
    ('Problemas Fiscais',                                             'FAILED_DELIVERY'),
    ('Aguardando carta de correção',                                  'FAILED_DELIVERY'),
    ('Funcionario não autorizado a Receber Mercadorias',              'FAILED_DELIVERY'),
    ('Estrada/Entrada de acesso interditada',                         'FAILED_DELIVERY'),
    ('Cliente Destino Mudou de Endereço',                             'FAILED_DELIVERY'),
    ('Mercadoria em poder da SUFRAMA para internação',                'FAILED_DELIVERY'),
    ('Carga liberada(Cliente retira mercadoria na Transportadora)',   'FAILED_DELIVERY'),
]

CORREIOS_MAPPINGS = [
    # ── Collected / posted ────────────────────────────────────────────────────
    ('Etiqueta emitida',                                                  'COLLECTED'),
    ('Objeto postado',                                                    'COLLECTED'),
    ('Objeto postado após o horário limite da unidade',                   'COLLECTED'),

    # ── In transit ───────────────────────────────────────────────────────────
    ('Objeto recebido na unidade de distribuição',                        'IN_TRANSIT'),
    ('Objeto em transferência - por favor aguarde',                       'IN_TRANSIT'),
    ('Objeto encaminhado para retirada no endereço indicado',             'IN_TRANSIT'),
    ('Favor desconsiderar a informação anterior',                         'IN_TRANSIT'),

    # ── Out for delivery ──────────────────────────────────────────────────────
    ('Objeto está em rota de entrega',                                    'OUT_FOR_DELIVERY'),
    ('Objeto saiu para entrega ao destinatário',                          'OUT_FOR_DELIVERY'),
    ('Objeto será entregue em instantes',                                 'OUT_FOR_DELIVERY'),

    # ── Delivered ─────────────────────────────────────────────────────────────
    ('Objeto entregue ao destinatário',                                   'DELIVERED'),

    # ── Returned ─────────────────────────────────────────────────────────────
    ('Objeto entregue ao remetente',                                      'RETURNED'),
    ('Objeto saiu para entrega ao remetente',                             'RETURNED'),

    # ── Failed delivery ───────────────────────────────────────────────────────
    ('Objeto aguardando retirada no endereço indicado',                   'FAILED_DELIVERY'),
    ('Objeto não entregue - cliente desconhecido no local',               'FAILED_DELIVERY'),
    ('Objeto não entregue - Endereço inexistente',                        'FAILED_DELIVERY'),
    ('Objeto não entregue - endereço incorreto',                          'FAILED_DELIVERY'),
    ('Objeto não entregue - endereço insuficiente',                       'FAILED_DELIVERY'),
    ('Objeto não entregue - Endereço insuficiente',                       'FAILED_DELIVERY'),
    ('Objeto não entregue - carteiro não atendido',                       'FAILED_DELIVERY'),
    ('Objeto não entregue - prazo de retirada encerrado',                 'FAILED_DELIVERY'),
    ('Objeto não retirado - Prazo de retirada encerrado',                 'FAILED_DELIVERY'),
    ('Inconsistências no endereçamento do objeto',                        'FAILED_DELIVERY'),
    ('Inconsistências no endereçamento do objeto.',                       'FAILED_DELIVERY'),
    ('Tentativa de entrega não efetuada',                                 'FAILED_DELIVERY'),
    ('Saída para entrega cancelada',                                      'FAILED_DELIVERY'),
    ('Direcionado para entrega em unidade dos Correios a pedido do cliente', 'FAILED_DELIVERY'),

    # ── Cancelled ─────────────────────────────────────────────────────────────
    ('Objeto não postado',    'CANCELLED'),
    ('Objeo não postado',     'CANCELLED'),   # typo in original carrier system
    ('Objeo não pppostado',   'CANCELLED'),   # typo in original carrier system
]


class Command(BaseCommand):
    help = 'Create Carrier and StatusMapping records for Global Cargo and Correios'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be created without persisting to the database',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        if dry_run:
            self.stdout.write(self.style.WARNING('\n  [DRY-RUN] No changes will be saved.\n'))

        tracking_config = getattr(settings, 'TRACKING', {})
        carriers_config = tracking_config.get('CARRIERS', {})

        self._seed_global_cargo(carriers_config.get('GLOBAL_CARGO', {}), dry_run)
        self._seed_correios(carriers_config.get('CORREIOS', {}), dry_run)

        self.stdout.write(self.style.SUCCESS('\n  Seed complete!\n'))

    def _seed_global_cargo(self, config, dry_run):
        from tracking.domain.carrier import Carrier

        self.stdout.write('\n' + '─' * 60)
        self.stdout.write(self.style.HTTP_INFO('  GLOBAL CARGO'))
        self.stdout.write('─' * 60)

        carrier_data = {
            'name': 'Global Cargo',
            'adapter_class': 'tracking.adapters.global_cargo.GlobalCargoAdapter',
            'is_active': True,
            'polling_interval': 300,
            'config': {
                'API_URL': config.get('API_URL', ''),
                'TOKEN': config.get('TOKEN', ''),
                'SINCE_BOOTSTRAP': config.get('SINCE_BOOTSTRAP', ''),
            },
        }

        if not dry_run:
            carrier, created = Carrier.objects.update_or_create(
                code='global_cargo',
                defaults=carrier_data,
            )
            action = 'created' if created else 'updated'
            self.stdout.write(self.style.SUCCESS(f'  ✓ Carrier {action}: {carrier}'))
        else:
            self.stdout.write(f'  [DRY] Carrier: global_cargo — {carrier_data["name"]}')
            carrier = None

        self._seed_mappings('global_cargo', carrier, GLOBAL_CARGO_MAPPINGS, dry_run)

    def _seed_correios(self, config, dry_run):
        from tracking.domain.carrier import Carrier

        self.stdout.write('\n' + '─' * 60)
        self.stdout.write(self.style.HTTP_INFO('  CORREIOS'))
        self.stdout.write('─' * 60)

        carrier_data = {
            'name': 'Correios',
            'adapter_class': 'tracking.adapters.correios.CorreiosAdapter',
            'is_active': True,
            'polling_interval': 300,
            'config': {
                'API_URL': config.get('API_URL', ''),
                'TOKEN_URL': config.get('TOKEN_URL', ''),
                'USERNAME': config.get('USERNAME', ''),
                'PASSWORD': config.get('PASSWORD', ''),
                'CARTAO_POSTAGEM': config.get('CARTAO_POSTAGEM', ''),
            },
        }

        if not dry_run:
            carrier, created = Carrier.objects.update_or_create(
                code='correios',
                defaults=carrier_data,
            )
            action = 'created' if created else 'updated'
            self.stdout.write(self.style.SUCCESS(f'  ✓ Carrier {action}: {carrier}'))
        else:
            self.stdout.write(f'  [DRY] Carrier: correios — {carrier_data["name"]}')
            carrier = None

        self._seed_mappings('correios', carrier, CORREIOS_MAPPINGS, dry_run)

    def _seed_mappings(self, carrier_code, carrier, mappings, dry_run):
        from tracking.domain.status_mapping import StatusMapping

        created_count = 0
        skipped_count = 0

        for original_value, unified_value in mappings:
            if dry_run:
                self.stdout.write(f'    [DRY] "{original_value}" → {unified_value}')
                continue

            _, created = StatusMapping.objects.get_or_create(
                carrier=carrier,
                original_value=original_value,
                defaults={'unified_value': unified_value},
            )
            if created:
                created_count += 1
            else:
                skipped_count += 1

        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f'  ✓ StatusMappings: {created_count} created, {skipped_count} already existed'
                )
            )
