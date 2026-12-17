"""Read both supported chapter-request layouts in offline provider fixtures."""
import json


def chapter_context(request):
    prompt = request['prompt'].split('\n\nThe previous response failed validation:')[0]
    tail = json.loads(prompt.split('\n')[-1])
    if not request.get('cached_prompt'):
        return tail
    shared = json.loads(request['cached_prompt'].split('\n', 1)[1])
    for key in shared.keys() & tail.keys() - {'documents'}:
        assert shared[key] == tail[key]
    documents = {**shared.get('documents', {}), **tail.get('documents', {})}
    return {**shared, **tail, 'documents': documents}
