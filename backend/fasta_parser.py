
class SequenceError(Exception):
    pass


class SequenceRecord:
    def __init__(self, id, description, sequence):
        self.id = id
        self.description = description
        self.sequence = sequence
        self.length = len(sequence)

    def to_dict(self):
        return {
            "id": self.id,
            "description": self.description,
            "sequence": self.sequence,
            "length": self.length
        }


def parse_sequences(text):
    records = []
    current_id = None
    current_description = ""
    current_sequence = []

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        if line.startswith(">"):
            if current_id is not None:
                records.append(
                    create_record(
                        current_id,
                        current_description,
                        current_sequence
                    )
                )

            header = line[1:].strip()

            if not header:
                raise SequenceError("Empty FASTA header")

            parts = header.split(maxsplit=1)
            current_id = parts[0]
            current_description = parts[1] if len(parts) > 1 else ""
            current_sequence = []

        else:
            if current_id is None:
                raise SequenceError("FASTA header missing")

            current_sequence.append(line)

    if current_id is not None:
        records.append(
            create_record(
                current_id,
                current_description,
                current_sequence
            )
        )

    if not records:
        raise SequenceError("No sequences found")

    return records


def create_record(id, description, sequence_parts):
    sequence = "".join(sequence_parts).upper()
    sequence = "".join(sequence.split())

    if not sequence:
        raise SequenceError("Empty DNA sequence")

    if any(base not in "ACGTN" for base in sequence):
        raise SequenceError("Invalid DNA sequence")

    return SequenceRecord(id, description, sequence)
