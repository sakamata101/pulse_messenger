import time
from .models.device import Device
from .models.message import Message
from .network.connection import TCPMessenger
from .network.discovery import DiscoveryService
from .utils.helpers import local_hostname, local_ip, new_uuid

# 1. Создаем первого пользователя (Алиса)
alice_id = new_uuid()
alice_chat = TCPMessenger(
    device_id=alice_id,
    on_payload=lambda payload: print(f'📩 Алиса получила пакет: {payload}'),
    on_delivery=lambda dev_id, msg_id, ok: print(f'📬 Статус доставки для Алисы ({msg_id}): {ok}'),
)
alice_port = alice_chat.start()

# 2. Создаем второго пользователя (Боб)
bob_id = new_uuid()
bob_chat = TCPMessenger(
    device_id=bob_id,
    on_payload=lambda payload: print(f'📩 Боб получил пакет: {payload}'),
    on_delivery=lambda dev_id, msg_id, ok: print(f'✅ Боб отправил сообщение {msg_id} -> Успешно: {ok}'),
)
bob_port = bob_chat.start()

# 3. Запускаем радар поиска для Алисы
alice_radar = DiscoveryService(
    device_id=alice_id,
    username='Алиса',
    hostname=local_hostname(),
    tcp_port=alice_port,
    on_device=lambda dev: print(f'📡 Радар нашел: {dev.display_name} ({dev.ip}:{dev.port})'),
)
alice_radar.start()

print(f'🚀 Движок запущен! Алиса на порту {alice_port}, Боб на порту {bob_port}')
time.sleep(2)

# 4. Боб отправляет тестовое сообщение Алисе
alice_device = Device(
    device_id=alice_id,
    username='Алиса',
    hostname=local_hostname(),
    ip=local_ip(),
    port=alice_port,
)
msg = Message(contact_id=alice_id, content='Привет! Мессенджер работает!', outgoing=True)
bob_chat.send(alice_device, msg.payload(sender_id=bob_id))

time.sleep(2)

# 5. Аккуратно всё выключаем
alice_radar.stop()
alice_chat.stop()
bob_chat.stop()
print('🏁 Тест успешно завершен!')
