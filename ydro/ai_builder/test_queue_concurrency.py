import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from rest_framework.test import APIClient


@override_settings(STUDIO_DEMO_ENABLED=True, STUDIO_CINEMATIC_ENABLED=True,
                   STUDIO_WORKER_REQUIRED=False, STUDIO_AI_PROVIDER='demo')
class ConcurrentQueueTests(TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_concurrent_requests_are_serialized_per_owner(self):
        owners = [get_user_model().objects.create_user(username=f'owner-{i}') for i in range(2)]
        barrier = Barrier(3)

        def enqueue(owner):
            try:
                client = APIClient()
                client.force_authenticate(owner)
                barrier.wait(timeout=10)
                response = client.post('/api/studio/projects/', {
                    'name': 'Fixture', 'prompt': 'Fixture site', 'engine': 'cinematic',
                }, format='json')
                return response.status_code, response.data.get('id')
            finally:
                connections.close_all()

        with tempfile.TemporaryDirectory() as jobs, override_settings(STUDIO_JOB_ROOT=jobs):
            with ThreadPoolExecutor(max_workers=3) as pool:
                first, duplicate, other = pool.map(enqueue, [owners[0], owners[0], owners[1]])
            self.assertCountEqual([first[0], duplicate[0]], [202, 409])
            self.assertEqual(other[0], 202)
            ids = {str(pk) for code, pk in (first, duplicate, other) if code == 202}
            self.assertEqual({p.stem for p in (Path(jobs) / 'pending').glob('*.json')}, ids)
