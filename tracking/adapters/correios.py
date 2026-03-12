# -*- coding: utf-8 -*-
import logging
from datetime import datetime
import requests
from .base import BaseTMSAdapter

logger = logging.getLogger(__name__)


class CorreiosAdapter(BaseTMSAdapter):
    """
    Adapter for Correios (Brazilian postal service) — pull per tracking number mode.

    API: srorastro/v1 — requires explicit tracking code per request.
    Auth: short-lived Bearer token renewed via BasicAuth with a postage card number.

    carrier.config keys:
        API_URL         → https://api.correios.com.br/srorastro/v1/objetos
        TOKEN_URL       → https://api.correios.com.br/token/v1/autentica/cartaopostagem
        USERNAME        → API username
        PASSWORD        → API password
        CARTAO_POSTAGEM → postage card number

    Token is cached in memory on the instance. For production, use a distributed
    cache (Redis) so tokens are shared across workers.
    """

    _cached_token = None

    def _get_token(self) -> str:
        if self._cached_token:
            return self._cached_token

        response = requests.post(
            self.config.get('TOKEN_URL', ''),
            json={'numero': self.config.get('CARTAO_POSTAGEM', '')},
            auth=(self.config.get('USERNAME', ''), self.config.get('PASSWORD', '')),
            headers={'Content-Type': 'application/json'},
            timeout=30,
        )
        response.raise_for_status()
        token = response.json().get('token', '')
        CorreiosAdapter._cached_token = token
        return token

    def invalidate_token(self):
        CorreiosAdapter._cached_token = None

    def fetch_tracking(self, tracking_number: str) -> dict:
        api_url = self.config.get('API_URL', '')
        token = self._get_token()

        url = f'{api_url}?codigosObjetos={tracking_number}&resultado=T'
        headers = {'accept': 'application/json', 'Authorization': f'Bearer {token}'}

        response = requests.get(url, headers=headers, timeout=30)

        # Token expired — refresh and retry once
        if response.status_code == 401:
            self.invalidate_token()
            token = self._get_token()
            headers['Authorization'] = f'Bearer {token}'
            response = requests.get(url, headers=headers, timeout=30)

        response.raise_for_status()
        return response.json()

    def parse_events(self, raw_data: dict) -> list:
        events = []

        for obj in raw_data.get('objetos', []):
            for evento in obj.get('eventos', []):
                dt_str = evento.get('dtHrCriado', '')
                try:
                    event_timestamp = datetime.fromisoformat(dt_str).replace(tzinfo=None)
                except (ValueError, AttributeError):
                    logger.warning('Correios: invalid timestamp "%s" — skipped', dt_str)
                    continue

                original_status = evento.get('descricao', '')
                detalhe = evento.get('detalhe', '')

                unidade = evento.get('unidade') or {}
                endereco = unidade.get('endereco') or {}
                cidade = endereco.get('cidade', '')
                uf = endereco.get('uf', '')
                location = f'{cidade}/{uf}' if cidade else uf

                unidade_destino = evento.get('unidadeDestino') or {}
                end_destino = unidade_destino.get('endereco') or {}
                cidade_destino = end_destino.get('cidade', '')
                uf_destino = end_destino.get('uf', '')
                destino = f'{cidade_destino}/{uf_destino}' if cidade_destino else ''

                description = original_status
                if detalhe:
                    description += f' | {detalhe}'
                if destino:
                    description += f' → {destino}'

                events.append({
                    'original_status': original_status,
                    'event_timestamp': event_timestamp,
                    'description': description,
                    'location': location,
                    'raw_payload': evento,
                })

        return events
