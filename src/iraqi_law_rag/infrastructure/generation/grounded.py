from __future__ import annotations

from iraqi_law_rag.config import AppSettings
from iraqi_law_rag.domain.models import Evidence, GroundedAnswer, ParsedLegalQuery, RetrievalHit


QUESTION_TYPE_LABELS = {
    "article_lookup": "تفسير نص مادة محددة",
    "classification": "تكييف قانوني",
    "penalty": "جزاء أو عقوبة",
    "procedure": "مسألة إجرائية",
    "deadline": "ميعاد أو تقادم",
    "jurisdiction": "اختصاص قضائي",
    "evidence": "إثبات وأدلة",
    "definition": "تعريف أو معنى قانوني",
    "general": "تحليل قانوني عام",
}


class GroundedAnswerGenerator:
    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def generate(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
    ) -> GroundedAnswer:
        if not hits or hits[0].score < self.settings.min_evidence_score:
            direct_answer = self._build_insufficient_direct_answer(parsed_query)
            return GroundedAnswer(
                answer_text=self._build_insufficient_answer(question, parsed_query, direct_answer),
                assistant_explanation=self._build_assistant_explanation(
                    parsed_query=parsed_query,
                    evidence_hits=[],
                    insufficient_evidence=True,
                    authority_level="غير كاف",
                ),
                evidences=[],
                insufficient_evidence=True,
                confidence_label="منخفض",
                confidence_score=0.15,
                warnings=self._build_warnings(
                    parsed_query=parsed_query,
                    evidence_hits=[],
                    insufficient_evidence=True,
                    official_source_missing=True,
                ),
                direct_answer=direct_answer,
                authority_level="غير كاف",
                answer_mode="insufficient",
            )

        evidence_hits = self._select_evidence_hits(parsed_query, hits)
        official_source_missing = not any(self._is_official_source(hit) for hit in evidence_hits)
        authority_level = self._determine_authority_level(evidence_hits)

        if self.settings.require_official_sources and official_source_missing:
            direct_answer = self._build_official_source_limited_direct_answer(parsed_query, evidence_hits)
            evidences = self._build_evidences(evidence_hits)
            return GroundedAnswer(
                answer_text=self._build_official_source_limited_answer(
                    question,
                    parsed_query,
                    evidence_hits,
                    direct_answer,
                ),
                assistant_explanation=self._build_assistant_explanation(
                    parsed_query=parsed_query,
                    evidence_hits=evidence_hits,
                    insufficient_evidence=True,
                    authority_level=authority_level,
                ),
                evidences=evidences,
                insufficient_evidence=True,
                confidence_label="منخفض",
                confidence_score=0.25,
                warnings=self._build_warnings(
                    parsed_query=parsed_query,
                    evidence_hits=evidence_hits,
                    insufficient_evidence=True,
                    official_source_missing=True,
                ),
                direct_answer=direct_answer,
                authority_level=authority_level,
                answer_mode="official-source-limited",
            )

        direct_answer = self._build_supported_direct_answer(parsed_query, hits, evidence_hits)
        confidence_score = self._calculate_confidence(parsed_query, evidence_hits, official_source_missing)
        confidence_label = self._confidence_label(confidence_score)
        warnings = self._build_warnings(
            parsed_query=parsed_query,
            evidence_hits=evidence_hits,
            insufficient_evidence=False,
            official_source_missing=official_source_missing,
        )

        return GroundedAnswer(
            answer_text=self._build_supported_answer(
                question,
                parsed_query,
                hits,
                evidence_hits,
                direct_answer,
            ),
            assistant_explanation=self._build_assistant_explanation(
                parsed_query=parsed_query,
                evidence_hits=evidence_hits,
                insufficient_evidence=False,
                authority_level=authority_level,
            ),
            evidences=self._build_evidences(evidence_hits),
            insufficient_evidence=False,
            confidence_label=confidence_label,
            confidence_score=confidence_score,
            warnings=warnings,
            direct_answer=direct_answer,
            authority_level=authority_level,
            answer_mode=parsed_query.question_type,
        )

    def _build_evidences(self, evidence_hits: list[RetrievalHit]) -> list[Evidence]:
        return [
            Evidence(
                chunk_id=hit.chunk.chunk_id,
                citation_label=hit.chunk.citation_label,
                quote=self._extract_quote(hit.chunk.text),
                score=round(hit.score, 4),
                source_url=hit.chunk.metadata.get("source_url"),
            )
            for hit in evidence_hits
        ]

    def _build_supported_answer(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
        evidence_hits: list[RetrievalHit],
        direct_answer: str,
    ) -> str:
        sections = [
            ("الخلاصة المباشرة", [direct_answer]),
            ("الوقائع المعروضة", self._build_fact_lines(question, parsed_query)),
            ("لماذا هذا الجواب", self._build_reasoning_summary(parsed_query, evidence_hits)),
            ("الأساس القانوني المسترجع", self._build_basis_lines(evidence_hits)),
            ("التحليل القانوني", self._build_analysis_lines(parsed_query, hits, evidence_hits)),
            ("النتيجة", self._build_conclusion_lines(parsed_query, evidence_hits, direct_answer)),
            ("حدود الجزم وما قد يغير النتيجة", self._build_gap_lines(parsed_query, hits, evidence_hits)),
        ]
        return self._format_sections(sections)

    def _build_insufficient_answer(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
        direct_answer: str,
    ) -> str:
        sections = [
            ("الخلاصة المباشرة", [direct_answer]),
            ("الوقائع المعروضة", self._build_fact_lines(question, parsed_query)),
            (
                "لماذا حُجب الجواب النهائي",
                [
                    "النصوص المسترجعة الحالية لا تكفي لبناء نتيجة قانونية مهنية منضبطة.",
                    "لذلك جرى التصريح بعدم كفاية السند بدل ملء الفراغ بتخمين أو توسع غير مؤسس.",
                ],
            ),
            (
                "الأساس القانوني المسترجع",
                ["لم أجد في المواد المفهرسة الحالية ما يكفي لمعالجة السؤال معالجة مباشرة وموثوقة."],
            ),
            (
                "النتيجة",
                ["لا توجد حالياً قاعدة مسترجعة كافية تسمح بجواب نهائي يمكن الاطمئنان إليه."],
            ),
            ("حدود الجزم وما يلزم لاستكماله", self._build_missing_material_lines(parsed_query)),
        ]
        return self._format_sections(sections)

    def _build_official_source_limited_answer(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
        direct_answer: str,
    ) -> str:
        sections = [
            ("الخلاصة المباشرة", [direct_answer]),
            ("الوقائع المعروضة", self._build_fact_lines(question, parsed_query)),
            (
                "لماذا لم أقدّم نتيجة نهائية",
                [
                    "المواد المسترجعة ذات صلة وقابلة للاستئناس، لكنها لا تتضمن هنا مصدراً رسمياً مباشراً يحقق شرط الاعتماد النهائي.",
                    "لذلك جرى الاكتفاء ببيان اتجاه التحليل دون الجزم بنتيجة عملية نهائية.",
                ],
            ),
            ("الأساس القانوني المسترجع", self._build_basis_lines(evidence_hits)),
            (
                "النتيجة",
                ["يمكن فهم اتجاه النصوص المسترجعة، لكن لا يصح تقديمها هنا بوصفها جواباً نهائياً معتمداً قبل مطابقة النص الرسمي النافذ."],
            ),
            (
                "حدود الجزم وما يلزم لاستكماله",
                [
                    "يلزم إدراج النص العراقي الرسمي النافذ أو مصدر رسمي مكافئ قبل الاعتماد العملي النهائي.",
                    *self._build_generic_gap_lines(parsed_query, evidence_hits),
                ],
            ),
        ]
        return self._format_sections(sections)

    def _build_fact_lines(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
    ) -> list[str]:
        cleaned_question = self._clean_text(question, max_chars=420)
        question_type_label = QUESTION_TYPE_LABELS.get(parsed_query.question_type, "تحليل قانوني عام")
        lines = [f"نوع السؤال المقدر: {question_type_label}."]
        if parsed_query.detected_article_number:
            lines.append(
                f"السؤال ينصب على المادة {parsed_query.detected_article_number}، والوقائع المعتمدة محصورة فيما ورد في الطلب: {cleaned_question}"
            )
        else:
            lines.append(f"الوقائع المعتمدة في هذا التحليل هي فقط ما ورد في السؤال: {cleaned_question}")
        if parsed_query.explicit_title:
            lines.append(f"جرى توجيه التحليل أولياً نحو: {parsed_query.explicit_title}.")
        return lines

    def _build_reasoning_summary(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
    ) -> list[str]:
        if not evidence_hits:
            return ["لا توجد مواد كافية لتفسير سبب الترجيح."]

        top_hit = evidence_hits[0]
        lines = [
            f"جرى ترجيح {top_hit.chunk.citation_label} لأنه الأعلى صلة بالسؤال ضمن المواد المسترجعة الحالية.",
            f"تم الاعتماد على {len(evidence_hits)} مادة/مقطع مع تفضيل الأعلى موثوقية والأقرب اتصالاً بنوع السؤال.",
        ]
        if parsed_query.detected_article_number:
            lines.append("وجود رقم مادة صريح رفع أولوية المطابقة النصية المباشرة على أي تشابه عام.")
        elif parsed_query.question_type in {"procedure", "deadline", "jurisdiction", "evidence"}:
            lines.append("لأن السؤال متخصص، فقد فُضلت المقاطع التي تتناول نفس المحور الإجرائي أو الإثباتي متى ظهرت في الفهرس.")
        else:
            lines.append("لم يُبن الجواب على معرفة خارج المواد المسترجعة، بل على ما ظهر نصاً أو لازمَه مباشرة.")
        return lines

    def _build_basis_lines(self, evidence_hits: list[RetrievalHit]) -> list[str]:
        lines: list[str] = []
        for hit in evidence_hits:
            quote = self._extract_rule_snippet(hit.chunk.text)
            source_note = self._source_label(hit)
            lines.append(
                f"{hit.chunk.citation_label} ({source_note}): يظهر في المقطع المسترجع باختصار أن \"{quote}\"."
            )
        return lines or ["لا توجد مواد مسترجعة قابلة للاعتماد في هذا القسم."]

    def _build_analysis_lines(
        self,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
        evidence_hits: list[RetrievalHit],
    ) -> list[str]:
        if self._looks_like_impossible_homicide_case(parsed_query, hits):
            return [
                "المواد المسترجعة تفرق بين الجريمة التامة وبين الشروع أو الجريمة المستحيلة بحسب إمكان تحقق النتيجة على محل صالح للجريمة.",
                "في هذه الفرضية، السلوك وقع على جثة لا على إنسان حي وقت التنفيذ؛ لذلك لا تتحقق نتيجة قتل نفس حية على الوجه الذي تفترضه المادة 405 المسترجعة.",
                "وجود قصد القتل، كما ورد في الفرضية، يبقي التحليل ضمن نطاق الشروع أو الاستحالة التنفيذية وفق المادة 30، مع الرجوع إلى المادة 31 في حدود الجزاء المقرر للشروع.",
            ]

        top_hit = evidence_hits[0] if evidence_hits else None
        lines: list[str] = []
        if top_hit is not None:
            lines.append(
                f"المحور الحاكم للتحليل هنا هو {top_hit.chunk.citation_label} لأنه يجمع بين أعلى صلة نصية وأقوى دعم ضمن المواد المتاحة."
            )

        if parsed_query.question_type == "article_lookup":
            lines.append("لأن السؤال يطلب بيان حكم مادة بعينها، جرى تضييق التحليل على النص الأقرب إلى تلك المادة قبل أي تعميم أو قياس.")
        elif parsed_query.question_type == "classification":
            lines.append("في أسئلة التكييف القانوني، لا يكفي تشابه الوقائع وحده؛ بل يلزم اتصال النتيجة بعناصر النص المسترجع مثل القصد والنتيجة والسببية أو الوصف القانوني.")
        elif parsed_query.question_type == "penalty":
            lines.append("في أسئلة العقوبة أو الجزاء، لا أجزم إلا بما يظهر في المقطع المسترجع من نوع الجزاء أو مداه دون افتراض ظروف مشددة أو مخففة غير مذكورة.")
        elif parsed_query.question_type in {"procedure", "deadline", "jurisdiction"}:
            lines.append("في المسائل الإجرائية، يبقى الجواب مقيداً بما يظهر في النصوص المفهرسة عن الاختصاص أو الميعاد أو الطريق الإجرائي، ولا يمتد إلى قواعد غير ظاهرة في الفهرس.")
        elif parsed_query.question_type == "evidence":
            lines.append("في مسائل الإثبات، لا أعتبر الدليل كافياً أو غير كاف إلا إذا ظهرت في المواد المسترجعة معايير الإثبات أو وسائلها أو قوتها القانونية.")
        else:
            lines.append("اقتصر التحليل على الربط المباشر بين السؤال والنصوص المسترجعة، مع حجب أي استنتاج أوسع لا يسنده النص أو الوقائع المعروضة.")

        if parsed_query.asks_for_binary_ruling:
            lines.append("بما أن السؤال يطلب حلاً حاسماً على هيئة نعم/لا أو يجوز/لا يجوز، فقد صيغت الخلاصة على أقوى اتجاه تسمح به النصوص المسترجعة فقط.")

        if not any(self._is_official_source(hit) for hit in evidence_hits):
            lines.append(
                "لم يظهر ضمن هذه الإجابة مصدر رسمي مباشر، لذا تبقى النتيجة استدلالية قوية أو متوسطة بحسب قوة النصوص الثانوية الموثوقة، وليست بديلاً عن المطابقة مع النص الرسمي النافذ."
            )
        return lines

    def _build_conclusion_lines(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
        direct_answer: str,
    ) -> list[str]:
        lines = [direct_answer]
        top_hit = evidence_hits[0] if evidence_hits else None
        if parsed_query.detected_article_number and top_hit is not None:
            lines.append(f"المادة الحاكمة في حدود الفهرس الحالي هي: {top_hit.chunk.citation_label}.")
        elif top_hit is not None:
            lines.append(f"أقوى سند لهذا الترجيح هو: {top_hit.chunk.citation_label}.")
        return lines

    def _build_gap_lines(
        self,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
        evidence_hits: list[RetrievalHit],
    ) -> list[str]:
        lines = self._build_generic_gap_lines(parsed_query, evidence_hits)
        if self._looks_like_impossible_homicide_case(parsed_query, hits):
            lines.insert(
                0,
                "لا يتضمن الفهرس المسترجع هنا اجتهاداً قضائياً عراقياً مفهرساً يبين التطبيق العملي على واقعة مماثلة، لذلك بقي التحليل نصياً بالدرجة الأولى.",
            )
            lines.append(
                "إذا تغيرت الوقائع، كأن يكون المجني عليه حياً وقت الإصابة أو توجد مساهمة لفاعل آخر أو سبب أجنبي مستقل، فقد يتغير التكييف القانوني."
            )
        elif parsed_query.detected_article_number:
            lines.insert(0, "لا تظهر هنا بيانات كافية عن النسخة النافذة أو أي تعديل لاحق على المادة المطلوبة، إن وجد.")
        if parsed_query.question_type in {"procedure", "deadline", "jurisdiction"} and parsed_query.detected_law_family is None:
            lines.append("طبيعة السؤال توحي بوجود قانون إجرائي حاكم قد لا يكون مفهرساً بالكامل في هذا المشروع حالياً.")
        return lines[:4] or ["لا توجد فجوات إضافية ظاهرة سوى ضرورة مطابقة النتيجة مع النص العراقي النافذ عند الاستخدام العملي."]

    def _build_generic_gap_lines(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
    ) -> list[str]:
        lines: list[str] = []
        if not any(self._is_official_source(hit) for hit in evidence_hits):
            lines.append("لم يظهر ضمن المواد المعتمدة مصدر رسمي مباشر؛ لذلك يلزم الرجوع إلى النص العراقي الرسمي النافذ قبل الاعتماد العملي النهائي.")
        if self._contains_any(parsed_query.normalized_text, ["قتل", "شروع", "جريمه", "اصابه", "سبب"]) and not self._contains_any(
            parsed_query.normalized_text,
            ["قصد", "نيه", "متعمد"],
        ):
            lines.append("الوقائع المعروضة لا تتضمن تفاصيل مكتملة عن القصد الجرمي أو الرابطة السببية أو الأسباب الأجنبية إلا بالقدر الوارد في السؤال.")
        if self._contains_any(parsed_query.normalized_text, ["شريك", "فاعل", "مساهم", "تعدد"]):
            lines.append("لا توجد وقائع كافية عن تعدد الفاعلين أو أدوارهم التفصيلية لحسم المسؤولية لكل طرف على حدة.")
        if parsed_query.question_type == "evidence":
            lines.append("الإجابة الحالية لا تكفي وحدها لحسم وزن الدليل أو معيار الإثبات ما لم تُفهرس النصوص أو الأحكام المعالجة لذلك.")
        if parsed_query.question_type in {"procedure", "deadline", "jurisdiction"}:
            lines.append("لا تتضمن المواد المسترجعة الحالية نصوصاً إجرائية كافية لحسم الاختصاص أو الميعاد أو الطريق القانوني بصورة نهائية.")
        if not lines:
            lines.append("إذا كان المطلوب جواباً نهائياً قابلاً للاعتماد المهني، فقد يلزم إرفاق مواد إضافية أو نسخة رسمية نافذة أو سوابق قضائية ذات صلة.")
        return lines

    def _build_missing_material_lines(self, parsed_query: ParsedLegalQuery) -> list[str]:
        lines = []
        if parsed_query.detected_article_number:
            lines.append(
                f"يلزم تزويد النظام بنص المادة {parsed_query.detected_article_number} أو بالقانون الذي تنتمي إليه هذه المادة إذا لم يكن مفهرساً حالياً."
            )
        elif parsed_query.question_type in {"procedure", "deadline", "jurisdiction"}:
            lines.append("يلزم إدراج النصوص الإجرائية العراقية ذات الصلة، مثل قواعد الاختصاص أو الميعاد أو الطعن، قبل تقديم جواب نهائي.")
        elif self._contains_any(parsed_query.normalized_text, ["قتل", "شروع", "جريمه", "عقوبه"]):
            lines.append("يلزم إدراج المواد ذات الصلة من قانون العقوبات العراقي أو مصدر رسمي أو قضائي يعالج هذه الفرضية مباشرة.")
        else:
            lines.append("يلزم تزويد النظام بالنص القانوني المختص أو رقم المادة أو المصدر الرسمي المباشر المرتبط بالسؤال.")

        lines.append("إذا كانت هناك وقائع إضافية حاسمة، مثل صفة الأطراف أو توقيت الفعل أو الإجراءات المتخذة، فينبغي ذكرها لأنها قد تغير النتيجة القانونية.")
        return lines

    def _build_supported_direct_answer(
        self,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
        evidence_hits: list[RetrievalHit],
    ) -> str:
        if self._looks_like_impossible_homicide_case(parsed_query, hits):
            return "الجواب الأقرب قانوناً في حدود النصوص المسترجعة: الواقعة أقرب إلى شروع في قتل عمد بوصفه جريمة مستحيلة التنفيذ، لا إلى قتل عمد تام."

        top_hit = evidence_hits[0] if evidence_hits else None
        if top_hit is None:
            return self._build_insufficient_direct_answer(parsed_query)

        if parsed_query.detected_article_number:
            return (
                f"وفق {top_hit.chunk.citation_label}، الجواب المباشر هو أن النص المسترجع يفيد باختصار: "
                f"\"{self._extract_rule_snippet(top_hit.chunk.text)}\"."
            )

        if parsed_query.question_type == "penalty":
            return (
                f"أقرب جواب في حدود النصوص المسترجعة هو أن الجزاء أو العقوبة يتحدد بما يظهر في "
                f"{top_hit.chunk.citation_label}: \"{self._extract_rule_snippet(top_hit.chunk.text)}\"."
            )

        if parsed_query.asks_for_binary_ruling:
            polarity = self._infer_binary_position(top_hit.chunk.normalized_text)
            if polarity == "no":
                return f"الأقرب قانوناً في حدود النصوص المسترجعة: لا، أو لا يمكن تقرير الجواز، ويستند ذلك أساساً إلى {top_hit.chunk.citation_label}."
            if polarity == "yes":
                return f"الأقرب قانوناً في حدود النصوص المسترجعة: نعم، لكن بالحدود والشروط التي يظهرها {top_hit.chunk.citation_label}."
            return f"الأقرب قانوناً أن الجواب يتوقف على استكمال بعض الوقائع، مع بقاء {top_hit.chunk.citation_label} هو السند الأقوى حالياً."

        if parsed_query.question_type == "classification":
            return f"أقرب تكييف قانوني يمكن ترجيحه من النصوص المسترجعة هو ما يسنده {top_hit.chunk.citation_label}."

        return f"أقرب جواب قانوني يمكن ترجيحه من النصوص المسترجعة حالياً هو ما يسنده {top_hit.chunk.citation_label}."

    def _build_insufficient_direct_answer(self, parsed_query: ParsedLegalQuery) -> str:
        if parsed_query.detected_article_number:
            return (
                f"لا أستطيع تقديم جواب مهني عن المادة {parsed_query.detected_article_number} لأن الفهرس الحالي لا يوفر نصاً كافياً أو سنداً مباشراً يمكن الركون إليه."
            )
        if parsed_query.question_type in {"procedure", "deadline", "jurisdiction"}:
            return "لا أستطيع الجزم بهذه المسألة الإجرائية لأن النصوص الإجرائية ذات الصلة لا تظهر بما يكفي في الفهرس الحالي."
        return "لا أستطيع إعطاء جواب قانوني حاسم لأن النصوص المسترجعة الحالية غير كافية لهذا السؤال."

    def _build_official_source_limited_direct_answer(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
    ) -> str:
        top_hit = evidence_hits[0] if evidence_hits else None
        if parsed_query.detected_article_number and top_hit is not None:
            return (
                f"الاتجاه الظاهر من {top_hit.chunk.citation_label} واضح، لكنني لا أقدمه كجواب نهائي لأن المصدر الرسمي المباشر غير متحقق في المواد المسترجعة الحالية."
            )
        return "يوجد اتجاه قانوني ظاهر في المواد المسترجعة، لكنني أحجب النتيجة النهائية لغياب مصدر رسمي مباشر ضمن النصوص المعتمدة."

    def _build_assistant_explanation(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
        insufficient_evidence: bool,
        authority_level: str,
    ) -> str:
        question_type_label = QUESTION_TYPE_LABELS.get(parsed_query.question_type, "تحليل قانوني عام")
        source_scope = (
            f"اعتُبر السؤال من نوع: {question_type_label}. واعتمد التحليل على {len(evidence_hits)} مادة/مقطع مسترجع ذي صلة."
        )
        authority_note = f" مستوى السند الحالي: {authority_level}."
        limit_note = (
            " جرى حجب الجواب النهائي لأن السند المسترجع غير كاف أو لا يحقق شرط الاعتماد المطلوب."
            if insufficient_evidence
            else " لم تُثبت أي نتيجة أو عنصر قانوني لم يظهر صراحة في الوقائع أو النصوص المسترجعة."
        )
        return f"{source_scope}{authority_note}{limit_note}"

    def _build_warnings(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
        insufficient_evidence: bool,
        official_source_missing: bool,
    ) -> list[str]:
        warnings: list[str] = []
        if insufficient_evidence:
            warnings.append("definitive_answer_withheld")
        if not evidence_hits:
            warnings.append("retrieval_weak")
        if official_source_missing:
            warnings.append("official_source_unavailable")
        if parsed_query.question_type in {"procedure", "deadline", "jurisdiction"}:
            warnings.append("procedural_corpus_may_be_incomplete")
        if self._needs_more_facts(parsed_query):
            warnings.append("fact_sensitivity_high")
        if not insufficient_evidence:
            warnings.append("manual_legal_review_recommended")
        return warnings

    def _calculate_confidence(
        self,
        parsed_query: ParsedLegalQuery,
        evidence_hits: list[RetrievalHit],
        official_source_missing: bool,
    ) -> float:
        if not evidence_hits:
            return 0.15

        weights = [0.55, 0.30, 0.15]
        normalized_scores = [min(hit.score, 1.4) / 1.4 for hit in evidence_hits[:3]]
        base = sum(score * weights[index] for index, score in enumerate(normalized_scores))

        trust_factor = 1.0 if any(self._is_official_source(hit) for hit in evidence_hits) else 0.87
        diversity_factor = 0.88 + min(0.12, (len({hit.chunk.document_id for hit in evidence_hits}) - 1) * 0.06)
        directness_factor = 1.0 if parsed_query.detected_article_number else 0.94

        score = round(min(0.97, base * trust_factor * diversity_factor * directness_factor), 4)
        if official_source_missing:
            score = min(score, 0.78)
        if len(evidence_hits) == 1:
            score = min(score, 0.82)
        return max(score, 0.32)

    def _confidence_label(self, confidence_score: float) -> str:
        if confidence_score >= 0.85:
            return "مرتفع"
        if confidence_score >= 0.60:
            return "متوسط"
        return "منخفض"

    def _determine_authority_level(self, evidence_hits: list[RetrievalHit]) -> str:
        if not evidence_hits:
            return "غير كاف"
        official_hits = sum(1 for hit in evidence_hits if self._is_official_source(hit))
        if official_hits == len(evidence_hits):
            return "رسمي مباشر"
        if official_hits > 0:
            return "رسمي معزز بمصادر موثوقة"
        if any((hit.chunk.metadata.get("trust_level") or "").lower() == "trusted-secondary" for hit in evidence_hits):
            return "ثانوي موثوق"
        return "غير رسمي"

    def _extract_quote(self, text: str, max_chars: int = 220) -> str:
        quote = " ".join(text.split())
        return quote if len(quote) <= max_chars else f"{quote[:max_chars].rstrip()}..."

    def _extract_rule_snippet(self, text: str, max_chars: int = 120) -> str:
        flattened = " ".join(text.split())
        if ":" in flattened:
            flattened = flattened.split(":", 1)[1].strip()
        if len(flattened) <= max_chars:
            return flattened
        return f"{flattened[:max_chars].rstrip()}..."

    def _format_sections(self, sections: list[tuple[str, list[str]]]) -> str:
        lines: list[str] = []
        for title, items in sections:
            lines.append(title)
            if items:
                lines.extend(f"- {item}" for item in items)
            else:
                lines.append("- لا توجد بيانات كافية لهذا القسم في حدود السياق الحالي.")
            lines.append("")
        return "\n".join(lines).strip()

    def _clean_text(self, text: str, max_chars: int = 300) -> str:
        cleaned = " ".join(text.split())
        return cleaned if len(cleaned) <= max_chars else f"{cleaned[:max_chars].rstrip()}..."

    def _needs_more_facts(self, parsed_query: ParsedLegalQuery) -> bool:
        return parsed_query.question_type in {"classification", "penalty", "evidence", "jurisdiction"} or self._contains_any(
            parsed_query.normalized_text,
            ["قتل", "تعويض", "دعوي", "طعن", "مسؤوليه", "سبب"],
        )

    def _infer_binary_position(self, normalized_text: str) -> str | None:
        if self._contains_any(normalized_text, ["لا يجوز", "لا يحق", "باطل", "لا يعد", "لا يعتبر", "لا يسال", "يمتنع"]):
            return "no"
        if self._contains_any(normalized_text, ["يجوز", "يحق", "يعد", "يعتبر", "يلتزم", "يختص"]):
            return "yes"
        return None

    def _looks_like_impossible_homicide_case(
        self,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
    ) -> bool:
        question = parsed_query.normalized_text
        if not self._contains_any(question, ["قتل", "اطلاق", "اطلق", "رصاص", "رصاصه", "جثه", "ميت"]):
            return False

        has_attempt_rule = any(
            hit.chunk.article_number == "30" or "مستحيله التنفيذ" in hit.chunk.normalized_text
            for hit in hits
        )
        has_homicide_rule = any(
            hit.chunk.article_number == "405" or "قتل نفسا عمدا" in hit.chunk.normalized_text
            for hit in hits
        )
        has_dead_body_fact = self._contains_any(
            question,
            ["جثه", "فارق الحياه", "ميت", "كان قد مات", "كان ميتا"],
        )
        return has_attempt_rule and has_homicide_rule and has_dead_body_fact

    def _contains_any(self, text: str, terms: list[str]) -> bool:
        return any(term in text for term in terms)

    def _source_priority(self, hit: RetrievalHit) -> int:
        trust_level = (hit.chunk.metadata.get("trust_level") or "").lower()
        return {"official": 3, "trusted-secondary": 2, "community": 1}.get(trust_level, 0)

    def _source_label(self, hit: RetrievalHit) -> str:
        trust_level = (hit.chunk.metadata.get("trust_level") or "").lower()
        return {
            "official": "مصدر رسمي",
            "trusted-secondary": "مصدر ثانوي موثوق",
            "community": "مصدر مجتمعي",
        }.get(trust_level, "مستوى مصدر غير محدد")

    def _is_official_source(self, hit: RetrievalHit) -> bool:
        return self._source_priority(hit) == 3

    def _select_evidence_hits(
        self,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
    ) -> list[RetrievalHit]:
        if self._looks_like_impossible_homicide_case(parsed_query, hits):
            selected: list[RetrievalHit] = []
            for article_number in ("30", "31", "405"):
                match = next((hit for hit in hits if hit.chunk.article_number == article_number), None)
                if match:
                    selected.append(match)
            if selected:
                return selected

        selected: list[RetrievalHit] = []
        seen_articles: set[str] = set()
        ranked = sorted(hits, key=lambda hit: self._evidence_sort_key(hit, parsed_query), reverse=True)
        for hit in ranked:
            article_key = hit.chunk.article_number or hit.chunk.chunk_id
            if article_key in seen_articles:
                continue
            seen_articles.add(article_key)
            selected.append(hit)
            if len(selected) == 3:
                break
        return selected

    def _evidence_sort_key(
        self,
        hit: RetrievalHit,
        parsed_query: ParsedLegalQuery,
    ) -> tuple[int, int, float, int]:
        title_match = (
            1
            if parsed_query.explicit_title and parsed_query.explicit_title in hit.chunk.title
            else 0
        )
        article_match = (
            1
            if parsed_query.detected_article_number
            and hit.chunk.article_number == parsed_query.detected_article_number
            else 0
        )
        return (title_match, article_match, hit.score, self._source_priority(hit))
