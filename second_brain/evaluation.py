"""Pure aggregation for retrieval and externally reviewed answer trials."""


def summarize_unanswerable(rows):
    """Count candidates for unanswerable prompts without treating recall as quality."""
    result = []
    strategies = sorted({row.get("strategy") for row in rows if row.get("strategy")})
    for strategy in strategies:
        group = [row for row in rows if row.get("strategy") == strategy]
        result.append({
            "strategy": strategy,
            "n": len(group),
            "with_candidates": sum(int(row.get("returned", 0) > 0) for row in group),
            "retrieval_only_not_answer_quality": True,
        })
    return result


def _validate_answers(answers, cases):
    if not isinstance(answers, list):
        raise ValueError("--answers debe contener una lista JSON.")
    case_keys = {(case.get("query"), case.get("strategy")) for case in cases}
    seen = set()
    for index, answer in enumerate(answers):
        if not isinstance(answer, dict):
            raise ValueError("Respuesta {}: se esperaba un objeto.".format(index + 1))
        key = (answer.get("query"), answer.get("strategy"))
        if key not in case_keys:
            raise ValueError("Respuesta {}: query y strategy no corresponden a un caso del benchmark.".format(index + 1))
        if key in seen:
            raise ValueError("Respuesta {}: query y strategy duplicados.".format(index + 1))
        seen.add(key)
        if type(answer.get("abstained")) is not bool:
            raise ValueError("Respuesta {}: abstained debe ser booleano.".format(index + 1))
        if answer.get("supported") is not None and type(answer.get("supported")) is not bool:
            raise ValueError("Respuesta {}: supported debe ser booleano o null; lo aporta una revisión externa.".format(index + 1))
        for field in ("input_tokens", "output_tokens"):
            value = answer.get(field)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Respuesta {}: {} debe ser entero no negativo o null.".format(index + 1, field))
    normalized = [{**answer, "supported": answer.get("supported"),
                   "input_tokens": answer.get("input_tokens"),
                   "output_tokens": answer.get("output_tokens")} for answer in answers]
    return {(answer["query"], answer["strategy"]): answer for answer in normalized}, normalized


def evaluate_answers(cases, answers):
    """Aggregate a supplied answer trial; never infer support from retrieval scores."""
    if answers is None:
        return {"status": "not_run"}
    by_key, normalized_answers = _validate_answers(answers, cases)
    classifications = {}
    for case in cases:
        key = (case.get("query"), case.get("strategy"))
        classification = case.get("classification", "answerable")
        # The three retrieval strategies duplicate each query. Count each query once
        # in an aggregate by strategy, while retaining the strategy in the key.
        classifications[key] = classification

    summary = []
    strategies = sorted({strategy for _, strategy in classifications})
    for strategy in strategies:
        for classification in ("answerable", "unanswerable"):
            keys = [key for key, value in classifications.items()
                    if key[1] == strategy and value == classification]
            if not keys:
                continue
            observed = [by_key[key] for key in keys if key in by_key]
            row = {"strategy": strategy, "classification": classification,
                   "n": len(keys), "evaluated": len(observed)}
            row["evaluation_coverage"] = len(observed) / len(keys) if keys else None
            if classification == "answerable":
                answered = sum(not answer["abstained"] for answer in observed)
                row.update({"answered": answered,
                            "answer_coverage": answered / len(observed) if observed else None,
                            "erroneous_abstentions": sum(answer["abstained"] for answer in observed),
                            "support_reviewed": sum(answer["supported"] is not None for answer in observed if not answer["abstained"]),
                            "externally_supported_answers": sum(answer["supported"] is True for answer in observed if not answer["abstained"]),
                            "externally_unsupported_answers": sum(answer["supported"] is False for answer in observed if not answer["abstained"])})
            else:
                abstained = sum(answer["abstained"] for answer in observed)
                answered = [answer for answer in observed if not answer["abstained"]]
                row.update({"abstained": abstained,
                            "abstention_rate": abstained / len(observed) if observed else None,
                            "answers": len(answered),
                            "unsupported_answers": sum(answer["supported"] is False for answer in answered),
                            "support_reviewed_answers": sum(answer["supported"] is not None for answer in answered),
                            "externally_supported_answers": sum(answer["supported"] is True for answer in answered)})
            summary.append(row)
    return {"status": "evaluated", "basis": "external_review_fields_only",
            "support_source": "answers[].supported supplied by reviewer; never inferred from retrieval scores",
            "summary": summary,
            "answers": normalized_answers}
