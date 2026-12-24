"""What an agent is made of, and how a child differs from its parent."""

from dataclasses import asdict, dataclass, replace

GENES = {
    "model": ("nova-micro", "nova-lite", "gpt-oss-20b", "gemma-3-12b", "nova-2-lite"),
    "prompt_id": ("p1", "p2", "p3", "p4", "p5", "p6"),  # p1 is the longest
    "examples": (0, 1, 3),
    "input_mode": ("full", "trimmed"),
    "checking_step": (False, True),
    "memory_mb": (256, 512, 1024, 2048),
}

# The same for every agent. It only stops a runaway reply, since unused tokens cost nothing.
MAX_OUTPUT_TOKENS = 1000


@dataclass(frozen=True)
class Genome:
    model: str
    prompt_id: str
    examples: int
    input_mode: str
    checking_step: bool
    memory_mb: int

    @property
    def genome_id(self):
        """The genes themselves, such as `nova-micro_p3_1_trimmed_check_512`.

        A saved job result holds only this id, so it has to say what was tested.
        """
        check = "check" if self.checking_step else "once"
        return f"{self.model}_{self.prompt_id}_{self.examples}_{self.input_mode}_{check}_{self.memory_mb}"

    @classmethod
    def from_id(cls, genome_id):
        model, prompt_id, examples, input_mode, check, memory_mb = genome_id.split("_")
        return cls(model, prompt_id, int(examples), input_mode, check == "check", int(memory_mb))

    def record(self, parent=None, generation=0):
        """This genome in the format of contracts/genome.schema.json."""
        return {"genome_id": self.genome_id, "parent_ids": [parent.genome_id] if parent else [],
                "generation": generation, **asdict(self), "max_output_tokens": MAX_OUTPUT_TOKENS}


def careful(genes):
    """The careful, expensive agent that every search tries to beat."""
    return Genome(genes["model"][-1], genes["prompt_id"][0], genes["examples"][-1], genes["input_mode"][0],
                  genes["checking_step"][-1], 1024 if 1024 in genes["memory_mb"] else genes["memory_mb"][-1])


START = careful(GENES)

# `genes` is GENES, or the part of it that was recorded.

def random_genome(rng, genes=GENES):
    return Genome(**{gene: rng.choice(values) for gene, values in genes.items()})


def mutate(genome, rng, genes=GENES):
    """Change one gene, or two genes one time in five."""
    can_change = [gene for gene, values in genes.items() if len(values) > 1]
    changes = {}
    for gene in rng.sample(can_change, 2 if rng.random() < 0.2 else 1):
        changes[gene] = rng.choice([v for v in genes[gene] if v != getattr(genome, gene)])
    return replace(genome, **changes)
