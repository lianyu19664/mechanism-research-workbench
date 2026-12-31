"""Send the result of this run's single Lake build to the registry."""
import os

from common import OUT, h, load, metadata, registry, require, save


def submit():
    job = load(OUT/'job.json')
    meta = job['meta']
    ticket = os.environ['TICKET']
    require(ticket == meta['ticket'] and meta['baseline'] == os.environ['GITHUB_SHA']
            and meta['run'] == os.environ['GITHUB_RUN_ID'] and h(meta) == job['pre'],
            'LEASE_BINDING')
    kernel = load(OUT/'kernel.json')
    require(kernel['mode'] == 'lake-build' and kernel['build'] == 0 and kernel['no_sorry'] is True
            and kernel['log'] == h((OUT/'build.out').read_bytes()), 'BUILD_INCOMPLETE')
    bundle = {key: meta[key] for key in ('ticket', 'run', 'claim', 'phase', 'baseline', 'head', 'manifest')}
    bundle.update(pre=job['pre'], spec=metadata(job['id'])['spec_digest'], charge=meta['reservation'],
                  subject=h([job['pre'], kernel['source'], kernel['environment']]),
                  kernel=kernel, proposal=job['proposal'])
    save(OUT/'bundle.json', bundle)
    result = registry('seal', {'ticket': ticket, 'bundle': bundle})
    require(result['state'] == 'PENDING' and result['ticket'] == ticket, 'SIGNAL')
    print('PENDING · awaiting GitHub job completion')
