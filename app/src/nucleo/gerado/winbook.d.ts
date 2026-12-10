import * as $protobuf from "protobufjs";
import Long = require("long");

/** Namespace winbook. */
export namespace winbook {

    /** Namespace v1. */
    namespace v1 {

        /**
         * Properties of an Envelope.
         * @deprecated Use winbook.v1.Envelope.$Properties instead.
         */
        interface IEnvelope extends winbook.v1.Envelope.$Properties {
        }

        /** Represents an Envelope. */
        class Envelope {

            /**
             * Constructs a new Envelope.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Envelope.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Envelope versao. */
            versao: number;

            /** Envelope sequencia. */
            sequencia: (number|Long);

            /** Envelope tsEnvioNs. */
            tsEnvioNs: (number|Long);

            /** Envelope estado. */
            estado?: (winbook.v1.Estado.$Properties|null);

            /** Envelope ack. */
            ack?: (winbook.v1.Ack.$Properties|null);

            /** Envelope erro. */
            erro?: (winbook.v1.ErroMsg.$Properties|null);

            /** Envelope pong. */
            pong?: (winbook.v1.Pong.$Properties|null);

            /** Envelope corpo. */
            corpo?: ("estado"|"ack"|"erro"|"pong");

            /**
             * Creates a new Envelope instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Envelope instance
             */
            static create(properties: winbook.v1.Envelope.$Shape): winbook.v1.Envelope & winbook.v1.Envelope.$Shape;
            static create(properties?: winbook.v1.Envelope.$Properties): winbook.v1.Envelope;

            /**
             * Encodes the specified Envelope message. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @param message Envelope message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Envelope.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Envelope message, length delimited. Does not implicitly {@link winbook.v1.Envelope.verify|verify} messages.
             * @param message Envelope message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Envelope.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Envelope message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Envelope & winbook.v1.Envelope.$Shape} Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Envelope & winbook.v1.Envelope.$Shape;

            /**
             * Decodes an Envelope message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Envelope & winbook.v1.Envelope.$Shape} Envelope
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Envelope & winbook.v1.Envelope.$Shape;

            /**
             * Verifies an Envelope message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Envelope message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Envelope
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Envelope;

            /**
             * Creates a plain object from an Envelope message. Also converts values to other types if specified.
             * @param message Envelope
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Envelope, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Envelope to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Envelope
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Envelope {

            /** Properties of an Envelope. */
            interface $Properties {

                /** Envelope versao */
                versao?: (number|null);

                /** Envelope sequencia */
                sequencia?: (number|Long|null);

                /** Envelope tsEnvioNs */
                tsEnvioNs?: (number|Long|null);

                /** Envelope estado */
                estado?: (winbook.v1.Estado.$Properties|null);

                /** Envelope ack */
                ack?: (winbook.v1.Ack.$Properties|null);

                /** Envelope erro */
                erro?: (winbook.v1.ErroMsg.$Properties|null);

                /** Envelope pong */
                pong?: (winbook.v1.Pong.$Properties|null);

                /** Envelope corpo */
                corpo?: ("estado"|"ack"|"erro"|"pong");

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Narrowed shape of an Envelope. */
            type $Shape = {
              versao?: number|null;
              sequencia?: number|Long|null;
              tsEnvioNs?: number|Long|null;
              estado?: winbook.v1.Estado.$Shape|null;
              ack?: winbook.v1.Ack.$Shape|null;
              erro?: winbook.v1.ErroMsg.$Shape|null;
              pong?: winbook.v1.Pong.$Shape|null;
              $unknowns?: Uint8Array[];
            } & (
              ({ corpo?: undefined; estado?: null; ack?: null; erro?: null; pong?: null }|{ corpo?: "estado"; estado: winbook.v1.Estado.$Shape; ack?: null; erro?: null; pong?: null }|{ corpo?: "ack"; estado?: null; ack: winbook.v1.Ack.$Shape; erro?: null; pong?: null }|{ corpo?: "erro"; estado?: null; ack?: null; erro: winbook.v1.ErroMsg.$Shape; pong?: null }|{ corpo?: "pong"; estado?: null; ack?: null; erro?: null; pong: winbook.v1.Pong.$Shape })
            );
        }

        /**
         * Properties of an Estado.
         * @deprecated Use winbook.v1.Estado.$Properties instead.
         */
        interface IEstado extends winbook.v1.Estado.$Properties {
        }

        /** Represents an Estado. */
        class Estado {

            /**
             * Constructs a new Estado.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Estado.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Estado ts. */
            ts: number;

            /** Estado mid. */
            mid?: (number|null);

            /** Estado bid. */
            bid?: (number|null);

            /** Estado ask. */
            ask?: (number|null);

            /** Estado spread. */
            spread?: (number|null);

            /** Estado ladder. */
            ladder: winbook.v1.Nivel.$Properties[];

            /** Estado zonas. */
            zonas: winbook.v1.Zona.$Properties[];

            /** Estado pernadas. */
            pernadas: number;

            /** Estado pernadaMediana. */
            pernadaMediana?: (number|null);

            /** Estado alvo. */
            alvo?: (number|null);

            /** Estado stop. */
            stop?: (number|null);

            /** Estado posicao. */
            posicao?: (winbook.v1.Posicao.$Properties|null);

            /** Estado trades. */
            trades: winbook.v1.Trade.$Properties[];

            /** Estado stats. */
            stats?: (winbook.v1.Stats.$Properties|null);

            /** Estado sigma. */
            sigma?: (number|null);

            /** Estado ponte. */
            ponte: boolean;

            /** Estado ponteEstado. */
            ponteEstado: string;

            /** Estado ativo. */
            ativo: boolean;

            /** Estado modo. */
            modo: string;

            /** Estado ponteErro. */
            ponteErro?: (string|null);

            /** Estado agressaoCompra. */
            agressaoCompra: (number|Long);

            /** Estado agressaoVenda. */
            agressaoVenda: (number|Long);

            /** Estado volAgressivoCompra. */
            volAgressivoCompra: number;

            /** Estado volAgressivoVenda. */
            volAgressivoVenda: number;

            /** Estado volPorSegundo. */
            volPorSegundo: winbook.v1.VolumeSegundo.$Properties[];

            /** Estado coleta. */
            coleta?: (winbook.v1.Coleta.$Properties|null);

            /** Estado arquivo. */
            arquivo?: (winbook.v1.Arquivo.$Properties|null);

            /** Estado motor. */
            motor?: (winbook.v1.Motor.$Properties|null);

            /** Estado microestrutura. */
            microestrutura?: (winbook.v1.Microestrutura.$Properties|null);

            /** Estado erro. */
            erro?: (string|null);

            /** Estado risco. */
            risco?: (winbook.v1.Risco.$Properties|null);

            /** Estado semDadoS. */
            semDadoS?: (number|null);

            /**
             * Creates a new Estado instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Estado instance
             */
            static create(properties: winbook.v1.Estado.$Shape): winbook.v1.Estado & winbook.v1.Estado.$Shape;
            static create(properties?: winbook.v1.Estado.$Properties): winbook.v1.Estado;

            /**
             * Encodes the specified Estado message. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @param message Estado message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Estado.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Estado message, length delimited. Does not implicitly {@link winbook.v1.Estado.verify|verify} messages.
             * @param message Estado message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Estado.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Estado message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Estado & winbook.v1.Estado.$Shape} Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Estado & winbook.v1.Estado.$Shape;

            /**
             * Decodes an Estado message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Estado & winbook.v1.Estado.$Shape} Estado
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Estado & winbook.v1.Estado.$Shape;

            /**
             * Verifies an Estado message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Estado message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Estado
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Estado;

            /**
             * Creates a plain object from an Estado message. Also converts values to other types if specified.
             * @param message Estado
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Estado, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Estado to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Estado
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Estado {

            /** Properties of an Estado. */
            interface $Properties {

                /** Estado ts */
                ts?: (number|null);

                /** Estado mid */
                mid?: (number|null);

                /** Estado bid */
                bid?: (number|null);

                /** Estado ask */
                ask?: (number|null);

                /** Estado spread */
                spread?: (number|null);

                /** Estado ladder */
                ladder?: (winbook.v1.Nivel.$Properties[]|null);

                /** Estado zonas */
                zonas?: (winbook.v1.Zona.$Properties[]|null);

                /** Estado pernadas */
                pernadas?: (number|null);

                /** Estado pernadaMediana */
                pernadaMediana?: (number|null);

                /** Estado alvo */
                alvo?: (number|null);

                /** Estado stop */
                stop?: (number|null);

                /** Estado posicao */
                posicao?: (winbook.v1.Posicao.$Properties|null);

                /** Estado trades */
                trades?: (winbook.v1.Trade.$Properties[]|null);

                /** Estado stats */
                stats?: (winbook.v1.Stats.$Properties|null);

                /** Estado sigma */
                sigma?: (number|null);

                /** Estado ponte */
                ponte?: (boolean|null);

                /** Estado ponteEstado */
                ponteEstado?: (string|null);

                /** Estado ativo */
                ativo?: (boolean|null);

                /** Estado modo */
                modo?: (string|null);

                /** Estado ponteErro */
                ponteErro?: (string|null);

                /** Estado agressaoCompra */
                agressaoCompra?: (number|Long|null);

                /** Estado agressaoVenda */
                agressaoVenda?: (number|Long|null);

                /** Estado volAgressivoCompra */
                volAgressivoCompra?: (number|null);

                /** Estado volAgressivoVenda */
                volAgressivoVenda?: (number|null);

                /** Estado volPorSegundo */
                volPorSegundo?: (winbook.v1.VolumeSegundo.$Properties[]|null);

                /** Estado coleta */
                coleta?: (winbook.v1.Coleta.$Properties|null);

                /** Estado arquivo */
                arquivo?: (winbook.v1.Arquivo.$Properties|null);

                /** Estado motor */
                motor?: (winbook.v1.Motor.$Properties|null);

                /** Estado microestrutura */
                microestrutura?: (winbook.v1.Microestrutura.$Properties|null);

                /** Estado erro */
                erro?: (string|null);

                /** Estado risco */
                risco?: (winbook.v1.Risco.$Properties|null);

                /** Estado semDadoS */
                semDadoS?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of an Estado. */
            type $Shape = winbook.v1.Estado.$Properties;
        }

        /**
         * Properties of a Nivel.
         * @deprecated Use winbook.v1.Nivel.$Properties instead.
         */
        interface INivel extends winbook.v1.Nivel.$Properties {
        }

        /** Represents a Nivel. */
        class Nivel {

            /**
             * Constructs a new Nivel.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Nivel.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Nivel lado. */
            lado: number;

            /** Nivel preco. */
            preco: number;

            /** Nivel volume. */
            volume: number;

            /**
             * Creates a new Nivel instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Nivel instance
             */
            static create(properties: winbook.v1.Nivel.$Shape): winbook.v1.Nivel & winbook.v1.Nivel.$Shape;
            static create(properties?: winbook.v1.Nivel.$Properties): winbook.v1.Nivel;

            /**
             * Encodes the specified Nivel message. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @param message Nivel message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Nivel.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Nivel message, length delimited. Does not implicitly {@link winbook.v1.Nivel.verify|verify} messages.
             * @param message Nivel message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Nivel.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Nivel message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Nivel & winbook.v1.Nivel.$Shape} Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Nivel & winbook.v1.Nivel.$Shape;

            /**
             * Decodes a Nivel message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Nivel & winbook.v1.Nivel.$Shape} Nivel
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Nivel & winbook.v1.Nivel.$Shape;

            /**
             * Verifies a Nivel message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Nivel message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Nivel
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Nivel;

            /**
             * Creates a plain object from a Nivel message. Also converts values to other types if specified.
             * @param message Nivel
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Nivel, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Nivel to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Nivel
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Nivel {

            /** Properties of a Nivel. */
            interface $Properties {

                /** Nivel lado */
                lado?: (number|null);

                /** Nivel preco */
                preco?: (number|null);

                /** Nivel volume */
                volume?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Nivel. */
            type $Shape = winbook.v1.Nivel.$Properties;
        }

        /**
         * Properties of a Zona.
         * @deprecated Use winbook.v1.Zona.$Properties instead.
         */
        interface IZona extends winbook.v1.Zona.$Properties {
        }

        /** Represents a Zona. */
        class Zona {

            /**
             * Constructs a new Zona.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Zona.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Zona lo. */
            lo: number;

            /** Zona hi. */
            hi: number;

            /**
             * Creates a new Zona instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Zona instance
             */
            static create(properties: winbook.v1.Zona.$Shape): winbook.v1.Zona & winbook.v1.Zona.$Shape;
            static create(properties?: winbook.v1.Zona.$Properties): winbook.v1.Zona;

            /**
             * Encodes the specified Zona message. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @param message Zona message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Zona.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Zona message, length delimited. Does not implicitly {@link winbook.v1.Zona.verify|verify} messages.
             * @param message Zona message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Zona.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Zona message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Zona & winbook.v1.Zona.$Shape} Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Zona & winbook.v1.Zona.$Shape;

            /**
             * Decodes a Zona message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Zona & winbook.v1.Zona.$Shape} Zona
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Zona & winbook.v1.Zona.$Shape;

            /**
             * Verifies a Zona message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Zona message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Zona
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Zona;

            /**
             * Creates a plain object from a Zona message. Also converts values to other types if specified.
             * @param message Zona
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Zona, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Zona to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Zona
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Zona {

            /** Properties of a Zona. */
            interface $Properties {

                /** Zona lo */
                lo?: (number|null);

                /** Zona hi */
                hi?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Zona. */
            type $Shape = winbook.v1.Zona.$Properties;
        }

        /**
         * Properties of a Posicao.
         * @deprecated Use winbook.v1.Posicao.$Properties instead.
         */
        interface IPosicao extends winbook.v1.Posicao.$Properties {
        }

        /** Represents a Posicao. */
        class Posicao {

            /**
             * Constructs a new Posicao.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Posicao.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Posicao direcao. */
            direcao: number;

            /** Posicao entrada. */
            entrada: number;

            /** Posicao alvo. */
            alvo: number;

            /** Posicao stop. */
            stop: number;

            /** Posicao abre. */
            abre: (number|Long);

            /**
             * Creates a new Posicao instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Posicao instance
             */
            static create(properties: winbook.v1.Posicao.$Shape): winbook.v1.Posicao & winbook.v1.Posicao.$Shape;
            static create(properties?: winbook.v1.Posicao.$Properties): winbook.v1.Posicao;

            /**
             * Encodes the specified Posicao message. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @param message Posicao message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Posicao.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Posicao message, length delimited. Does not implicitly {@link winbook.v1.Posicao.verify|verify} messages.
             * @param message Posicao message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Posicao.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Posicao message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Posicao & winbook.v1.Posicao.$Shape} Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Posicao & winbook.v1.Posicao.$Shape;

            /**
             * Decodes a Posicao message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Posicao & winbook.v1.Posicao.$Shape} Posicao
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Posicao & winbook.v1.Posicao.$Shape;

            /**
             * Verifies a Posicao message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Posicao message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Posicao
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Posicao;

            /**
             * Creates a plain object from a Posicao message. Also converts values to other types if specified.
             * @param message Posicao
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Posicao, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Posicao to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Posicao
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Posicao {

            /** Properties of a Posicao. */
            interface $Properties {

                /** Posicao direcao */
                direcao?: (number|null);

                /** Posicao entrada */
                entrada?: (number|null);

                /** Posicao alvo */
                alvo?: (number|null);

                /** Posicao stop */
                stop?: (number|null);

                /** Posicao abre */
                abre?: (number|Long|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Posicao. */
            type $Shape = winbook.v1.Posicao.$Properties;
        }

        /**
         * Properties of a Trade.
         * @deprecated Use winbook.v1.Trade.$Properties instead.
         */
        interface ITrade extends winbook.v1.Trade.$Properties {
        }

        /** Represents a Trade. */
        class Trade {

            /**
             * Constructs a new Trade.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Trade.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Trade entrada. */
            entrada: number;

            /** Trade saida. */
            saida: number;

            /** Trade direcao. */
            direcao: number;

            /** Trade bruto. */
            bruto: number;

            /** Trade pnl. */
            pnl: number;

            /** Trade motivo. */
            motivo: string;

            /** Trade abre. */
            abre: (number|Long);

            /** Trade fecha. */
            fecha: (number|Long);

            /** Trade dur. */
            dur: number;

            /**
             * Creates a new Trade instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Trade instance
             */
            static create(properties: winbook.v1.Trade.$Shape): winbook.v1.Trade & winbook.v1.Trade.$Shape;
            static create(properties?: winbook.v1.Trade.$Properties): winbook.v1.Trade;

            /**
             * Encodes the specified Trade message. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @param message Trade message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Trade.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Trade message, length delimited. Does not implicitly {@link winbook.v1.Trade.verify|verify} messages.
             * @param message Trade message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Trade.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Trade message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Trade & winbook.v1.Trade.$Shape} Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Trade & winbook.v1.Trade.$Shape;

            /**
             * Decodes a Trade message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Trade & winbook.v1.Trade.$Shape} Trade
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Trade & winbook.v1.Trade.$Shape;

            /**
             * Verifies a Trade message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Trade message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Trade
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Trade;

            /**
             * Creates a plain object from a Trade message. Also converts values to other types if specified.
             * @param message Trade
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Trade, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Trade to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Trade
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Trade {

            /** Properties of a Trade. */
            interface $Properties {

                /** Trade entrada */
                entrada?: (number|null);

                /** Trade saida */
                saida?: (number|null);

                /** Trade direcao */
                direcao?: (number|null);

                /** Trade bruto */
                bruto?: (number|null);

                /** Trade pnl */
                pnl?: (number|null);

                /** Trade motivo */
                motivo?: (string|null);

                /** Trade abre */
                abre?: (number|Long|null);

                /** Trade fecha */
                fecha?: (number|Long|null);

                /** Trade dur */
                dur?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Trade. */
            type $Shape = winbook.v1.Trade.$Properties;
        }

        /**
         * Properties of a Stats.
         * @deprecated Use winbook.v1.Stats.$Properties instead.
         */
        interface IStats extends winbook.v1.Stats.$Properties {
        }

        /** Represents a Stats. */
        class Stats {

            /**
             * Constructs a new Stats.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Stats.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Stats n. */
            n: number;

            /** Stats total. */
            total: number;

            /** Stats mediana. */
            mediana?: (number|null);

            /** Stats acerto. */
            acerto?: (number|null);

            /**
             * Creates a new Stats instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Stats instance
             */
            static create(properties: winbook.v1.Stats.$Shape): winbook.v1.Stats & winbook.v1.Stats.$Shape;
            static create(properties?: winbook.v1.Stats.$Properties): winbook.v1.Stats;

            /**
             * Encodes the specified Stats message. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @param message Stats message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Stats.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Stats message, length delimited. Does not implicitly {@link winbook.v1.Stats.verify|verify} messages.
             * @param message Stats message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Stats.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Stats message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Stats & winbook.v1.Stats.$Shape} Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Stats & winbook.v1.Stats.$Shape;

            /**
             * Decodes a Stats message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Stats & winbook.v1.Stats.$Shape} Stats
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Stats & winbook.v1.Stats.$Shape;

            /**
             * Verifies a Stats message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Stats message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Stats
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Stats;

            /**
             * Creates a plain object from a Stats message. Also converts values to other types if specified.
             * @param message Stats
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Stats, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Stats to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Stats
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Stats {

            /** Properties of a Stats. */
            interface $Properties {

                /** Stats n */
                n?: (number|null);

                /** Stats total */
                total?: (number|null);

                /** Stats mediana */
                mediana?: (number|null);

                /** Stats acerto */
                acerto?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Stats. */
            type $Shape = winbook.v1.Stats.$Properties;
        }

        /**
         * Properties of a VolumeSegundo.
         * @deprecated Use winbook.v1.VolumeSegundo.$Properties instead.
         */
        interface IVolumeSegundo extends winbook.v1.VolumeSegundo.$Properties {
        }

        /** Represents a VolumeSegundo. */
        class VolumeSegundo {

            /**
             * Constructs a new VolumeSegundo.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.VolumeSegundo.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** VolumeSegundo epochS. */
            epochS: (number|Long);

            /** VolumeSegundo compraDecimos. */
            compraDecimos: number;

            /** VolumeSegundo vendaDecimos. */
            vendaDecimos: number;

            /**
             * Creates a new VolumeSegundo instance using the specified properties.
             * @param [properties] Properties to set
             * @returns VolumeSegundo instance
             */
            static create(properties: winbook.v1.VolumeSegundo.$Shape): winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape;
            static create(properties?: winbook.v1.VolumeSegundo.$Properties): winbook.v1.VolumeSegundo;

            /**
             * Encodes the specified VolumeSegundo message. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @param message VolumeSegundo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.VolumeSegundo.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified VolumeSegundo message, length delimited. Does not implicitly {@link winbook.v1.VolumeSegundo.verify|verify} messages.
             * @param message VolumeSegundo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.VolumeSegundo.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape} VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape;

            /**
             * Decodes a VolumeSegundo message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape} VolumeSegundo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.VolumeSegundo & winbook.v1.VolumeSegundo.$Shape;

            /**
             * Verifies a VolumeSegundo message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a VolumeSegundo message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns VolumeSegundo
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.VolumeSegundo;

            /**
             * Creates a plain object from a VolumeSegundo message. Also converts values to other types if specified.
             * @param message VolumeSegundo
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.VolumeSegundo, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this VolumeSegundo to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for VolumeSegundo
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace VolumeSegundo {

            /** Properties of a VolumeSegundo. */
            interface $Properties {

                /** VolumeSegundo epochS */
                epochS?: (number|Long|null);

                /** VolumeSegundo compraDecimos */
                compraDecimos?: (number|null);

                /** VolumeSegundo vendaDecimos */
                vendaDecimos?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a VolumeSegundo. */
            type $Shape = winbook.v1.VolumeSegundo.$Properties;
        }

        /**
         * Properties of a Coleta.
         * @deprecated Use winbook.v1.Coleta.$Properties instead.
         */
        interface IColeta extends winbook.v1.Coleta.$Properties {
        }

        /** Represents a Coleta. */
        class Coleta {

            /**
             * Constructs a new Coleta.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Coleta.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Coleta rttP50Ms. */
            rttP50Ms?: (number|null);

            /** Coleta rttP95Ms. */
            rttP95Ms?: (number|null);

            /** Coleta rttP99Ms. */
            rttP99Ms?: (number|null);

            /** Coleta ticks. */
            ticks: (number|Long);

            /** Coleta snapshots. */
            snapshots: (number|Long);

            /** Coleta cobertura. */
            cobertura?: (number|null);

            /** Coleta lacunas. */
            lacunas?: (number|null);

            /** Coleta lacunasS. */
            lacunasS?: (number|null);

            /** Coleta tickOk. */
            tickOk?: (boolean|null);

            /** Coleta bookOk. */
            bookOk?: (boolean|null);

            /** Coleta nTick. */
            nTick?: (number|Long|null);

            /** Coleta nSnap. */
            nSnap?: (number|Long|null);

            /** Coleta idadeTickS. */
            idadeTickS?: (number|null);

            /** Coleta idadeBookS. */
            idadeBookS?: (number|null);

            /** Coleta reconexoes. */
            reconexoes?: (number|Long|null);

            /**
             * Creates a new Coleta instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Coleta instance
             */
            static create(properties: winbook.v1.Coleta.$Shape): winbook.v1.Coleta & winbook.v1.Coleta.$Shape;
            static create(properties?: winbook.v1.Coleta.$Properties): winbook.v1.Coleta;

            /**
             * Encodes the specified Coleta message. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @param message Coleta message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Coleta.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Coleta message, length delimited. Does not implicitly {@link winbook.v1.Coleta.verify|verify} messages.
             * @param message Coleta message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Coleta.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Coleta message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Coleta & winbook.v1.Coleta.$Shape} Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Coleta & winbook.v1.Coleta.$Shape;

            /**
             * Decodes a Coleta message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Coleta & winbook.v1.Coleta.$Shape} Coleta
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Coleta & winbook.v1.Coleta.$Shape;

            /**
             * Verifies a Coleta message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Coleta message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Coleta
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Coleta;

            /**
             * Creates a plain object from a Coleta message. Also converts values to other types if specified.
             * @param message Coleta
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Coleta, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Coleta to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Coleta
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Coleta {

            /** Properties of a Coleta. */
            interface $Properties {

                /** Coleta rttP50Ms */
                rttP50Ms?: (number|null);

                /** Coleta rttP95Ms */
                rttP95Ms?: (number|null);

                /** Coleta rttP99Ms */
                rttP99Ms?: (number|null);

                /** Coleta ticks */
                ticks?: (number|Long|null);

                /** Coleta snapshots */
                snapshots?: (number|Long|null);

                /** Coleta cobertura */
                cobertura?: (number|null);

                /** Coleta lacunas */
                lacunas?: (number|null);

                /** Coleta lacunasS */
                lacunasS?: (number|null);

                /** Coleta tickOk */
                tickOk?: (boolean|null);

                /** Coleta bookOk */
                bookOk?: (boolean|null);

                /** Coleta nTick */
                nTick?: (number|Long|null);

                /** Coleta nSnap */
                nSnap?: (number|Long|null);

                /** Coleta idadeTickS */
                idadeTickS?: (number|null);

                /** Coleta idadeBookS */
                idadeBookS?: (number|null);

                /** Coleta reconexoes */
                reconexoes?: (number|Long|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Coleta. */
            type $Shape = winbook.v1.Coleta.$Properties;
        }

        /**
         * Properties of an Arquivo.
         * @deprecated Use winbook.v1.Arquivo.$Properties instead.
         */
        interface IArquivo extends winbook.v1.Arquivo.$Properties {
        }

        /** Represents an Arquivo. */
        class Arquivo {

            /**
             * Constructs a new Arquivo.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Arquivo.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Arquivo linhas. */
            linhas?: (number|Long|null);

            /** Arquivo mb. */
            mb?: (number|null);

            /** Arquivo caminho. */
            caminho?: (string|null);

            /**
             * Creates a new Arquivo instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Arquivo instance
             */
            static create(properties: winbook.v1.Arquivo.$Shape): winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape;
            static create(properties?: winbook.v1.Arquivo.$Properties): winbook.v1.Arquivo;

            /**
             * Encodes the specified Arquivo message. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @param message Arquivo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Arquivo.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Arquivo message, length delimited. Does not implicitly {@link winbook.v1.Arquivo.verify|verify} messages.
             * @param message Arquivo message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Arquivo.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Arquivo message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape} Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape;

            /**
             * Decodes an Arquivo message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape} Arquivo
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Arquivo & winbook.v1.Arquivo.$Shape;

            /**
             * Verifies an Arquivo message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Arquivo message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Arquivo
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Arquivo;

            /**
             * Creates a plain object from an Arquivo message. Also converts values to other types if specified.
             * @param message Arquivo
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Arquivo, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Arquivo to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Arquivo
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Arquivo {

            /** Properties of an Arquivo. */
            interface $Properties {

                /** Arquivo linhas */
                linhas?: (number|Long|null);

                /** Arquivo mb */
                mb?: (number|null);

                /** Arquivo caminho */
                caminho?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of an Arquivo. */
            type $Shape = winbook.v1.Arquivo.$Properties;
        }

        /**
         * Properties of a Motor.
         * @deprecated Use winbook.v1.Motor.$Properties instead.
         */
        interface IMotor extends winbook.v1.Motor.$Properties {
        }

        /** Represents a Motor. */
        class Motor {

            /**
             * Constructs a new Motor.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Motor.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Motor cicloMs. */
            cicloMs: number;

            /** Motor ciclos. */
            ciclos: (number|Long);

            /** Motor cicloP50. */
            cicloP50?: (number|null);

            /** Motor cicloP95. */
            cicloP95?: (number|null);

            /** Motor cicloP99. */
            cicloP99?: (number|null);

            /** Motor watchdog. */
            watchdog?: (winbook.v1.Watchdog.$Properties|null);

            /**
             * Creates a new Motor instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Motor instance
             */
            static create(properties: winbook.v1.Motor.$Shape): winbook.v1.Motor & winbook.v1.Motor.$Shape;
            static create(properties?: winbook.v1.Motor.$Properties): winbook.v1.Motor;

            /**
             * Encodes the specified Motor message. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @param message Motor message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Motor.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Motor message, length delimited. Does not implicitly {@link winbook.v1.Motor.verify|verify} messages.
             * @param message Motor message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Motor.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Motor message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Motor & winbook.v1.Motor.$Shape} Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Motor & winbook.v1.Motor.$Shape;

            /**
             * Decodes a Motor message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Motor & winbook.v1.Motor.$Shape} Motor
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Motor & winbook.v1.Motor.$Shape;

            /**
             * Verifies a Motor message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Motor message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Motor
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Motor;

            /**
             * Creates a plain object from a Motor message. Also converts values to other types if specified.
             * @param message Motor
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Motor, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Motor to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Motor
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Motor {

            /** Properties of a Motor. */
            interface $Properties {

                /** Motor cicloMs */
                cicloMs?: (number|null);

                /** Motor ciclos */
                ciclos?: (number|Long|null);

                /** Motor cicloP50 */
                cicloP50?: (number|null);

                /** Motor cicloP95 */
                cicloP95?: (number|null);

                /** Motor cicloP99 */
                cicloP99?: (number|null);

                /** Motor watchdog */
                watchdog?: (winbook.v1.Watchdog.$Properties|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Motor. */
            type $Shape = winbook.v1.Motor.$Properties;
        }

        /**
         * Properties of a Watchdog.
         * @deprecated Use winbook.v1.Watchdog.$Properties instead.
         */
        interface IWatchdog extends winbook.v1.Watchdog.$Properties {
        }

        /** Represents a Watchdog. */
        class Watchdog {

            /**
             * Constructs a new Watchdog.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Watchdog.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Watchdog ok. */
            ok: boolean;

            /** Watchdog motivo. */
            motivo?: (string|null);

            /** Watchdog ultimoS. */
            ultimoS?: (number|null);

            /**
             * Creates a new Watchdog instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Watchdog instance
             */
            static create(properties: winbook.v1.Watchdog.$Shape): winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape;
            static create(properties?: winbook.v1.Watchdog.$Properties): winbook.v1.Watchdog;

            /**
             * Encodes the specified Watchdog message. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @param message Watchdog message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Watchdog.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Watchdog message, length delimited. Does not implicitly {@link winbook.v1.Watchdog.verify|verify} messages.
             * @param message Watchdog message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Watchdog.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Watchdog message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape} Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape;

            /**
             * Decodes a Watchdog message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape} Watchdog
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Watchdog & winbook.v1.Watchdog.$Shape;

            /**
             * Verifies a Watchdog message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Watchdog message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Watchdog
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Watchdog;

            /**
             * Creates a plain object from a Watchdog message. Also converts values to other types if specified.
             * @param message Watchdog
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Watchdog, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Watchdog to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Watchdog
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Watchdog {

            /** Properties of a Watchdog. */
            interface $Properties {

                /** Watchdog ok */
                ok?: (boolean|null);

                /** Watchdog motivo */
                motivo?: (string|null);

                /** Watchdog ultimoS */
                ultimoS?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Watchdog. */
            type $Shape = winbook.v1.Watchdog.$Properties;
        }

        /**
         * Properties of a Microestrutura.
         * @deprecated Use winbook.v1.Microestrutura.$Properties instead.
         */
        interface IMicroestrutura extends winbook.v1.Microestrutura.$Properties {
        }

        /** Represents a Microestrutura. */
        class Microestrutura {

            /**
             * Constructs a new Microestrutura.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Microestrutura.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Microestrutura poc. */
            poc?: (number|null);

            /** Microestrutura vah. */
            vah?: (number|null);

            /** Microestrutura val. */
            val?: (number|null);

            /** Microestrutura delta. */
            delta?: (number|null);

            /** Microestrutura microprice. */
            microprice?: (number|null);

            /** Microestrutura bookSkew. */
            bookSkew?: (number|null);

            /** Microestrutura ofi. */
            ofi?: (number|null);

            /** Microestrutura absorcao. */
            absorcao?: (string|null);

            /** Microestrutura exaustao. */
            exaustao?: (string|null);

            /**
             * Creates a new Microestrutura instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Microestrutura instance
             */
            static create(properties: winbook.v1.Microestrutura.$Shape): winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape;
            static create(properties?: winbook.v1.Microestrutura.$Properties): winbook.v1.Microestrutura;

            /**
             * Encodes the specified Microestrutura message. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @param message Microestrutura message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Microestrutura.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Microestrutura message, length delimited. Does not implicitly {@link winbook.v1.Microestrutura.verify|verify} messages.
             * @param message Microestrutura message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Microestrutura.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Microestrutura message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape} Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape;

            /**
             * Decodes a Microestrutura message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape} Microestrutura
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Microestrutura & winbook.v1.Microestrutura.$Shape;

            /**
             * Verifies a Microestrutura message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Microestrutura message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Microestrutura
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Microestrutura;

            /**
             * Creates a plain object from a Microestrutura message. Also converts values to other types if specified.
             * @param message Microestrutura
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Microestrutura, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Microestrutura to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Microestrutura
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Microestrutura {

            /** Properties of a Microestrutura. */
            interface $Properties {

                /** Microestrutura poc */
                poc?: (number|null);

                /** Microestrutura vah */
                vah?: (number|null);

                /** Microestrutura val */
                val?: (number|null);

                /** Microestrutura delta */
                delta?: (number|null);

                /** Microestrutura microprice */
                microprice?: (number|null);

                /** Microestrutura bookSkew */
                bookSkew?: (number|null);

                /** Microestrutura ofi */
                ofi?: (number|null);

                /** Microestrutura absorcao */
                absorcao?: (string|null);

                /** Microestrutura exaustao */
                exaustao?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Microestrutura. */
            type $Shape = winbook.v1.Microestrutura.$Properties;
        }

        /**
         * Properties of a Risco.
         * @deprecated Use winbook.v1.Risco.$Properties instead.
         */
        interface IRisco extends winbook.v1.Risco.$Properties {
        }

        /** Represents a Risco. */
        class Risco {

            /**
             * Constructs a new Risco.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Risco.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Risco permitido. */
            permitido: boolean;

            /** Risco motivo. */
            motivo?: (string|null);

            /**
             * Creates a new Risco instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Risco instance
             */
            static create(properties: winbook.v1.Risco.$Shape): winbook.v1.Risco & winbook.v1.Risco.$Shape;
            static create(properties?: winbook.v1.Risco.$Properties): winbook.v1.Risco;

            /**
             * Encodes the specified Risco message. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @param message Risco message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Risco.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Risco message, length delimited. Does not implicitly {@link winbook.v1.Risco.verify|verify} messages.
             * @param message Risco message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Risco.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Risco message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Risco & winbook.v1.Risco.$Shape} Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Risco & winbook.v1.Risco.$Shape;

            /**
             * Decodes a Risco message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Risco & winbook.v1.Risco.$Shape} Risco
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Risco & winbook.v1.Risco.$Shape;

            /**
             * Verifies a Risco message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Risco message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Risco
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Risco;

            /**
             * Creates a plain object from a Risco message. Also converts values to other types if specified.
             * @param message Risco
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Risco, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Risco to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Risco
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Risco {

            /** Properties of a Risco. */
            interface $Properties {

                /** Risco permitido */
                permitido?: (boolean|null);

                /** Risco motivo */
                motivo?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Risco. */
            type $Shape = winbook.v1.Risco.$Properties;
        }

        /**
         * Properties of an Ack.
         * @deprecated Use winbook.v1.Ack.$Properties instead.
         */
        interface IAck extends winbook.v1.Ack.$Properties {
        }

        /** Represents an Ack. */
        class Ack {

            /**
             * Constructs a new Ack.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Ack.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Ack cmd. */
            cmd: string;

            /** Ack ok. */
            ok: boolean;

            /** Ack msg. */
            msg?: (string|null);

            /** Ack modo. */
            modo?: (string|null);

            /**
             * Creates a new Ack instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Ack instance
             */
            static create(properties: winbook.v1.Ack.$Shape): winbook.v1.Ack & winbook.v1.Ack.$Shape;
            static create(properties?: winbook.v1.Ack.$Properties): winbook.v1.Ack;

            /**
             * Encodes the specified Ack message. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @param message Ack message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Ack.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Ack message, length delimited. Does not implicitly {@link winbook.v1.Ack.verify|verify} messages.
             * @param message Ack message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Ack.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an Ack message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Ack & winbook.v1.Ack.$Shape} Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Ack & winbook.v1.Ack.$Shape;

            /**
             * Decodes an Ack message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Ack & winbook.v1.Ack.$Shape} Ack
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Ack & winbook.v1.Ack.$Shape;

            /**
             * Verifies an Ack message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an Ack message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Ack
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Ack;

            /**
             * Creates a plain object from an Ack message. Also converts values to other types if specified.
             * @param message Ack
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Ack, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Ack to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Ack
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Ack {

            /** Properties of an Ack. */
            interface $Properties {

                /** Ack cmd */
                cmd?: (string|null);

                /** Ack ok */
                ok?: (boolean|null);

                /** Ack msg */
                msg?: (string|null);

                /** Ack modo */
                modo?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of an Ack. */
            type $Shape = winbook.v1.Ack.$Properties;
        }

        /**
         * Properties of an ErroMsg.
         * @deprecated Use winbook.v1.ErroMsg.$Properties instead.
         */
        interface IErroMsg extends winbook.v1.ErroMsg.$Properties {
        }

        /** Represents an ErroMsg. */
        class ErroMsg {

            /**
             * Constructs a new ErroMsg.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.ErroMsg.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** ErroMsg msg. */
            msg: string;

            /** ErroMsg codigo. */
            codigo?: (string|null);

            /**
             * Creates a new ErroMsg instance using the specified properties.
             * @param [properties] Properties to set
             * @returns ErroMsg instance
             */
            static create(properties: winbook.v1.ErroMsg.$Shape): winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape;
            static create(properties?: winbook.v1.ErroMsg.$Properties): winbook.v1.ErroMsg;

            /**
             * Encodes the specified ErroMsg message. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @param message ErroMsg message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.ErroMsg.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified ErroMsg message, length delimited. Does not implicitly {@link winbook.v1.ErroMsg.verify|verify} messages.
             * @param message ErroMsg message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.ErroMsg.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes an ErroMsg message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape} ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape;

            /**
             * Decodes an ErroMsg message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape} ErroMsg
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.ErroMsg & winbook.v1.ErroMsg.$Shape;

            /**
             * Verifies an ErroMsg message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates an ErroMsg message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns ErroMsg
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.ErroMsg;

            /**
             * Creates a plain object from an ErroMsg message. Also converts values to other types if specified.
             * @param message ErroMsg
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.ErroMsg, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this ErroMsg to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for ErroMsg
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace ErroMsg {

            /** Properties of an ErroMsg. */
            interface $Properties {

                /** ErroMsg msg */
                msg?: (string|null);

                /** ErroMsg codigo */
                codigo?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of an ErroMsg. */
            type $Shape = winbook.v1.ErroMsg.$Properties;
        }

        /**
         * Properties of a Pong.
         * @deprecated Use winbook.v1.Pong.$Properties instead.
         */
        interface IPong extends winbook.v1.Pong.$Properties {
        }

        /** Represents a Pong. */
        class Pong {

            /**
             * Constructs a new Pong.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Pong.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Pong ts. */
            ts: number;

            /**
             * Creates a new Pong instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Pong instance
             */
            static create(properties: winbook.v1.Pong.$Shape): winbook.v1.Pong & winbook.v1.Pong.$Shape;
            static create(properties?: winbook.v1.Pong.$Properties): winbook.v1.Pong;

            /**
             * Encodes the specified Pong message. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @param message Pong message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Pong.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Pong message, length delimited. Does not implicitly {@link winbook.v1.Pong.verify|verify} messages.
             * @param message Pong message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Pong.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Pong message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Pong & winbook.v1.Pong.$Shape} Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Pong & winbook.v1.Pong.$Shape;

            /**
             * Decodes a Pong message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Pong & winbook.v1.Pong.$Shape} Pong
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Pong & winbook.v1.Pong.$Shape;

            /**
             * Verifies a Pong message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Pong message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Pong
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Pong;

            /**
             * Creates a plain object from a Pong message. Also converts values to other types if specified.
             * @param message Pong
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Pong, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Pong to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Pong
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Pong {

            /** Properties of a Pong. */
            interface $Properties {

                /** Pong ts */
                ts?: (number|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Pong. */
            type $Shape = winbook.v1.Pong.$Properties;
        }

        /**
         * Properties of a Hello.
         * @deprecated Use winbook.v1.Hello.$Properties instead.
         */
        interface IHello extends winbook.v1.Hello.$Properties {
        }

        /** Represents a Hello. */
        class Hello {

            /**
             * Constructs a new Hello.
             * @param [properties] Properties to set
             */
            constructor(properties?: winbook.v1.Hello.$Properties);

            /** Unknown fields preserved while decoding when enabled */
            $unknowns?: Uint8Array[];

            /** Hello versaoMin. */
            versaoMin: number;

            /** Hello versaoMax. */
            versaoMax: number;

            /** Hello codificacao. */
            codificacao: string;

            /**
             * Creates a new Hello instance using the specified properties.
             * @param [properties] Properties to set
             * @returns Hello instance
             */
            static create(properties: winbook.v1.Hello.$Shape): winbook.v1.Hello & winbook.v1.Hello.$Shape;
            static create(properties?: winbook.v1.Hello.$Properties): winbook.v1.Hello;

            /**
             * Encodes the specified Hello message. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @param message Hello message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encode(message: winbook.v1.Hello.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Encodes the specified Hello message, length delimited. Does not implicitly {@link winbook.v1.Hello.verify|verify} messages.
             * @param message Hello message or plain object to encode
             * @param [writer] Writer to encode to
             * @returns Writer
             */
            static encodeDelimited(message: winbook.v1.Hello.$Properties, writer?: $protobuf.Writer): $protobuf.Writer;

            /**
             * Decodes a Hello message from the specified reader or buffer.
             * @param reader Reader or buffer to decode from
             * @param [length] Message length if known beforehand
             * @returns {winbook.v1.Hello & winbook.v1.Hello.$Shape} Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decode(reader: ($protobuf.Reader|Uint8Array), length?: number): winbook.v1.Hello & winbook.v1.Hello.$Shape;

            /**
             * Decodes a Hello message from the specified reader or buffer, length delimited.
             * @param reader Reader or buffer to decode from
             * @returns {winbook.v1.Hello & winbook.v1.Hello.$Shape} Hello
             * @throws {Error} If the payload is not a reader or valid buffer
             * @throws {$protobuf.util.ProtocolError} If required fields are missing
             */
            static decodeDelimited(reader: ($protobuf.Reader|Uint8Array)): winbook.v1.Hello & winbook.v1.Hello.$Shape;

            /**
             * Verifies a Hello message.
             * @param message Plain object to verify
             * @returns `null` if valid, otherwise the reason why it is not
             */
            static verify(message: { [k: string]: any }): (string|null);

            /**
             * Creates a Hello message from a plain object. Also converts values to their respective internal types.
             * @param object Plain object
             * @returns Hello
             */
            static fromObject(object: { [k: string]: any }): winbook.v1.Hello;

            /**
             * Creates a plain object from a Hello message. Also converts values to other types if specified.
             * @param message Hello
             * @param [options] Conversion options
             * @returns Plain object
             */
            static toObject(message: winbook.v1.Hello, options?: $protobuf.IConversionOptions): { [k: string]: any };

            /**
             * Converts this Hello to JSON.
             * @returns JSON object
             */
            toJSON(): { [k: string]: any };

            /**
             * Gets the type url for Hello
             * @param [prefix] Custom type url prefix, defaults to `"type.googleapis.com"`
             * @returns The type url
             */
            static getTypeUrl(prefix?: string): string;
        }

        namespace Hello {

            /** Properties of a Hello. */
            interface $Properties {

                /** Hello versaoMin */
                versaoMin?: (number|null);

                /** Hello versaoMax */
                versaoMax?: (number|null);

                /** Hello codificacao */
                codificacao?: (string|null);

                /** Unknown fields preserved while decoding when enabled */
                $unknowns?: Uint8Array[];
            }

            /** Shape of a Hello. */
            type $Shape = winbook.v1.Hello.$Properties;
        }
    }
}
