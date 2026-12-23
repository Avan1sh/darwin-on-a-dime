"""What an agent is made of, and how a child differs from its parent."""

from dataclasses import dataclass, fields, replace

GENES = {
    "model": ("nova-micro", "nova-lite", "gpt-oss-20b", "gemma-3-12b", "nova-2-lite"),
    "prompt_id": ("p1", "p2", "p3", "p4", "p5", "p6"),  # p1 is the longest
    "examples": (0, 1, 3),
    "input_mode": ("full", "trimmed"),
    "checking_step": (False, True),
    "memory_mb": (256, 512, 1024, 2048),
}


@dataclass(frozen=True)
class Genome:
    model: str
    prompt_id: str
    examples: int
    input_mode: str
    checking_step: bool
    memory_mb: int


# The careful, expensive agent that every search tries to beat.
START = Genome("nova-2-lite", "p1", 3, "full", True, 1024)


def random_genome(rng):
    return Genome(**{gene: rng.choice(values) for gene, values in GENES.items()})


def mutate(genome, rng):
    """Change one gene, or two genes one time in five."""
    count = 2 if rng.random() < 0.2 else 1
    changes = {}
    for gene in rng.sample([f.name for f in fields(Genome)], count):
        options = [v for v in GENES[gene] if v != getattr(genome, gene)]
        changes[gene] = rng.choice(options)
    return replace(genome, **changes)
